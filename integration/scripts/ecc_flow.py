#!/usr/bin/env python3
"""Prepare an ICsprout55 project. ECC owns every implementation and analysis step."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import pll

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / 'integration/backend'
LIBS = ('SVT', 'LVT', 'HVT')
# ECC corner name, temperature, standard-cell conditions, IO conditions.
CORNERS = (
    ('MAX', 125, 'ss_v1p08_125c', 'ss_v1p08_v2p97_125c'),
    ('WCL', -40, 'ss_v1p08_-40c', 'ss_v1p08_v2p97_m40c'),
    ('TYP', 25, 'tt_v1p2_25c', 'tt_v1p20_v3p30_25c'),
    ('MIN', -40, 'ff_v1p32_-40c', 'ff_v1p32_v3p63_m40c'),
    ('ML', 125, 'ff_v1p32_125c', 'ff_v1p32_v3p63_125c'),
)


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(root, manifest, selected=None):
    expected = {name: sha for sha, name in (row.split() for row in manifest.read_text().splitlines())}
    for name in sorted(expected if selected is None else selected):
        if name not in expected or digest(root / name) != expected[name]:
            raise ValueError(f'ICsprout55 mainline file mismatch: {name}')
    return {name: expected[name] for name in (expected if selected is None else selected)}


def cell(vt, kind, suffix):
    return f'IP/STD_cell/ICsprout55_SC9T_BASIC_{vt}/{kind}/ICsprout55_9T{vt}_{suffix}'


def layout_files():
    return [cell(vt, 'gds', 'basic.gds') for vt in LIBS] + [
        'IP/IO/gds/IC055L_GPIO3P3V_CDG_6M_0901.gds', 'IP/IO/gds/IC055L_PAD_1P6M_5IM_T4M2.gds']


def pdk_inputs(root):
    fixed = verify(root, CONFIG / 'pdk.sha256')
    release = {cell(vt, 'liberty', f'{process}_basic_nldm.lib')
               for _, _, process, _ in CORNERS for vt in LIBS}
    release.update(layout_files())
    return fixed | verify(root, root / 'sha256/release-files.sha256', release)


def pdk_view(root, project):
    # The ECC v2 extractor looks up flat paths. Leave the PDK tree untouched.
    view = project / 'process'
    tech = view / 'techfile'
    tech.mkdir(parents=True)
    for name in ('IP', 'VERSION', 'prtech', 'pv'):
        (view / name).symlink_to(root / name)
    for source in (root / 'techfile').iterdir():
        (tech / source.name).symlink_to(source)
    for folder, pattern in [('tech', '*.tech'), ('signoff', '*.captab')]:
        for source in (root / 'techfile' / folder).glob(pattern):
            (tech / source.name).symlink_to(source)
    return view


def technology(view, chip, mapping_corner='MAX', *, pll_views=None):
    # Retain the v2 exclusions and restrict clock gating to the explicit RTL
    # instances. ECC CTS rejects the automatically gated single-sink domains.
    excluded = ['BENCX*', 'DFFSRQX*', 'DFFSRX*', '*AO222*', '*2BB2*', '*AOI222*',
                '*AOI33*', '*OA222*', '*OAI222*', '*OAI33*', '*NOR4*', 'ICG*', 'CKGT*']
    exclusions = 'dont_use = ' + json.dumps(excluded) if chip else ''
    lefs = [cell(vt, 'lef', 'basic.lef') for vt in LIBS]
    if chip:
        lefs.append('IP/IO/lef/IC055L_GPIO3P3V_CDG_6M.lef')

    if pll_views:
        lefs.append(str(pll_views / 'lef/PLL_TOP.lef'))

    def paths(items):
        return json.dumps([str(view / item) for item in items])

    if chip:
        exclusions += '\ngds = ' + paths(layout_files())
    if mapping_corner not in {c[0] for c in CORNERS}:
        raise ValueError(f'unknown ECC corner {mapping_corner}')
    corners = []
    for name, temp, process, io in CORNERS:
        libs = [cell(vt, 'liberty', f'{process}_basic_nldm.lib') for vt in LIBS]
        if chip:
            libs.append(f'IP/IO/liberty/ic055l_gpio3p3v_cdg_{io}_nldm.lib')
        if pll_views:
            # Pin data only. No path through the analog macro is characterized.
            model = {'MAX': 'max', 'WCL': 'max', 'MIN': 'min', 'ML': 'min', 'TYP': 'typ'}[name]
            libs.append(str(pll_views / f'lib/PLL_TOP_{model}.lib'))
        if name == mapping_corner:
            mapping = paths(libs)
        corners.append(f'  {{corner = "{name}", temperature = {temp}, path = {paths(libs)}}},')
    return f'''
[pdk]
name = "ics55"
root = {json.dumps(str(view))}
[pdk.overrides]
{exclusions}
lefs = {paths(lefs)}
libs = {mapping}

[params.sta]
max_parallel_corners = 3
signoff = [{{MAX = ["Cworst", "RCworst"], WCL = ["Cworst", "RCworst"], TYP = ["TYPICAL"], MIN = ["Cbest", "RCbest"], ML = ["Cbest", "RCbest"]}}]
liberty = [
{chr(10).join(corners)}
]
'''


def placement_profile(physical, enabled, density=None):
    """Select the placement target independently of die and core geometry."""
    if density is None:
        if not enabled:
            return physical
        density = 0.55
    if not 0.0 < density <= 1.0:
        raise ValueError('placement density must be in (0, 1]')
    section = '[params.step.placement.place]'
    if physical.count(section) != 1:
        raise ValueError('missing or duplicate placement section')
    return physical.replace(section, f'{section}\ntarget_density = {density}')


def frame(project, view, args):
    from export_tapeout import export, libraries
    src = export(ROOT, args.assembly, project / 'handoff', libraries(ROOT, args.libraries),
                 reference_pll=getattr(args, 'reference_pll', False))
    lock = json.loads((src / 'tapeout.lock.json').read_text())
    enabled = 'pll' in lock
    if any(slot['view'] == 'netlist' for slot in lock['slots']):
        raise ValueError('Hard macros require LEF, Liberty and GDS views. Signal-only handoff cannot implement them.')
    # The ECC front end defines SYNTHESIS. Only port declarations are needed
    # for process instances; the backend supplies the actual technology views.
    lines = ['handoff/checks/cells.blackbox.sv']
    for line in (src / 'synthesis.f').read_text().splitlines():
        if line.startswith('+incdir+'):
            lines.append('+incdir+handoff/' + line.removeprefix('+incdir+'))
        elif line.startswith('+define+'):
            if line != '+define+SYNTHESIS':
                lines.append(line)
        elif line:
            lines.append('handoff/' + line)
    (project / 'filelist.f').write_text('\n'.join(lines) + '\n')
    for name in ('io.json', 'timing.toml'):
        shutil.copyfile(CONFIG / name, project / name)
    physical = placement_profile((CONFIG / 'frame.toml').read_text(), enabled,
                                 getattr(args, 'placement_density', None))
    # Small user-only PLL assemblies are IO-limited. Snap vertical margins
    # to whole 1.8 um rows so iFP can fit the 720 um side of the pad ring.
    if enabled and not lock['reference']:
        physical = physical.replace('core_margin = [140, 140]', 'core_margin = [140, 140.4]')
    if enabled:
        timing = project / 'timing.toml'
        # A primary root on the REFCLK sink would make ECC trace through
        # the arc-less macro and claim CKOUT1 twice. Only CKOUT1 launches
        # a second tree. The portable SDC retains both frequency ratios.
        clocks = "create_clock -name pll_out -period 10.0 [get_pins u_pll/CKOUT1]\n"
        marker = "create_clock -name frame_clock -period 20.0 [get_ports clock]\n"
        text = timing.read_text()
        if text.count(marker) != 1:
            raise ValueError("PLL requires a 50 MHz board clock")
        timing.write_text(text.replace(marker, marker + clocks))
        # Shared 1.2 V rails for the abstract layout experiment only.
        pins = {'VDD': ('AVDD', 'DVDD', 'DVDD_DRV'), 'VSS': ('AVSS', 'DVSS', 'DVSS_DRV')}
        rules = [f'  {{net_name = "{net}", instance_pin_name = "{pin}", is_power = {str(net == "VDD").lower()}}},'
                 for net, group in pins.items() for pin in group]
        physical = physical.replace('global_connect = [', 'global_connect = [\n' + '\n'.join(rules))
    # ECC's IO-cell floorplan leaves external package pins without routing
    # shapes. Sizer's post-CTS global router requires a shape on each pin.
    skip = 'timing_optimization' if args.optimization == 'diff_opt' else 'diff_opt'
    return f'''[design]
name = "FrameTop"
top = "FrameTop"
rtl = ["filelist.f"]
sdc = "timing.toml"

[flow]
preset = "rtl2gds"
lec_engine = "kepler_formal"
max_parallel_steps = 3
skip_steps = ["{skip}"]
''' + physical.replace('@IO_DEFINITION@', str(project / 'io.json')).replace(
        '@RC_TECH@', str(view / 'techfile/ICsprout55_RCworst.tech'))


def invoke(ecc, project, *command):
    command = [ecc, *command]
    print('+', *command, flush=True)
    for index in range(1, 10000):
        log = project / f'{index:03d}-{command[1]}.log'
        if not log.exists():
            break
    # Short, private paths avoid a long temporary pathname stalling bundled ABC.
    with tempfile.TemporaryDirectory(prefix='ecc.', dir='/tmp') as scratch, log.open('x') as out:
        env = dict(os.environ, TMPDIR=scratch, NO_COLOR='1')
        if (project / 'process').exists():
            env['CHIPCOMPILER_ICS55_PDK_ROOT'] = str(project / 'process')
        proc = subprocess.run(command, cwd=project, env=env, stdout=out, stderr=subprocess.STDOUT)
    if proc.returncode:
        print(log.read_text(errors='replace')[-1800:], file=sys.stderr)
        raise RuntimeError(f'ECC exited {proc.returncode}, see {log}')
    return log


def environment():
    ecc = shutil.which(os.getenv('ECC', 'ecc'))
    if not ecc or not os.getenv('ICS55_PDK_ROOT'):
        raise ValueError('set ECC to the ECOS ecc CLI and ICS55_PDK_ROOT to the mainline PDK')
    return str(Path(ecc).absolute()), Path(os.environ['ICS55_PDK_ROOT']).resolve()


def initialise(project, ecc, root, inputs):
    project.mkdir(parents=True, exist_ok=False)
    view = pdk_view(root, project)
    metadata = {'ecc': ecc, 'ecc_sha256': digest(Path(ecc)), 'pdk_root': str(root), 'pdk': inputs,
                'runner_sha256': digest(Path(__file__))}
    manifest = Path(ecc).resolve().parents[1] / 'ecos-manifest.toml'
    if manifest.is_file():
        shutil.copyfile(manifest, project / 'ecos-manifest.toml')
        metadata['ecos_manifest_sha256'] = digest(manifest)
    (project / 'inputs.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    return view


def _collect(ecc, project, commands, errors):
    # A blocked gate may make several ECC commands fail independently.
    # Keep the original implementation failure first and record each log.
    for command in commands:
        try:
            log = invoke(ecc, project, *command)
            if '--plain' in command:
                print(log.read_text().strip(), flush=True)
        except (OSError, RuntimeError) as error:
            errors.append(str(error))


SIGNOFF_COMMANDS = (
    ('report', 'checklist', '--workspace', 'impl', '--json'),
    ('signoff', 'check', '--workspace', 'impl', '--plain'),
)


def run(ecc, project, *options, check_signoff=False):
    errors = []
    try:
        invoke(ecc, project, 'run', '--workspace', 'impl', '--plain', *options)
    except RuntimeError as error:
        errors.append(str(error))
    if (project / 'impl/home/flow.json').is_file():
        _collect(ecc, project, [('status', '--workspace', 'impl', '--plain')], errors)
        if check_signoff:
            _collect(ecc, project, SIGNOFF_COMMANDS, errors)
    elif check_signoff and not errors:
        errors.append('ECC did not produce a workspace for signoff')
    if errors:
        raise RuntimeError('\n'.join(errors))


def signoff(ecc, project):
    errors = []
    _collect(ecc, project, SIGNOFF_COMMANDS, errors)
    if errors:
        raise RuntimeError('\n'.join(errors))


def check_pll_layout(layout):
    """Cross-check one placed PLL and its logical pin associations in ECC's DEF."""
    instances = []
    pins = set()
    rails = {'VDD': set(), 'VSS': set()}
    with gzip.open(layout, 'rt') as stream:
        for line in stream:
            if 'PLL_TOP' in line:
                instances.append(line.strip())
            if '( u_pll ' in line:
                pins.update(re.findall(r'\( u_pll (\S+) \)', line))
            if line.startswith(('- VDD ', '- VSS ')):
                rails[line.split()[1]].update(re.findall(r'\( (?:\*|u_pll) (\S+) \)', line))
    if len(instances) != 1 or not re.match(r'- u_pll PLL_TOP\s+\+ (?:FIXED|PLACED) ', instances[0]):
        raise ValueError('expected one placed PLL_TOP u_pll in the filled DEF')
    expected = {'REFCLK', 'CKOUT1', 'EN', 'BP', 'SELECT', 'OD[0]', 'OD[1]'}
    expected.update(f'N[{i}]' for i in range(8))
    if expected - pins:
        raise ValueError(f'missing PLL signal pins: {sorted(expected - pins)}')
    for rail, names in [('VDD', {'AVDD', 'DVDD', 'DVDD_DRV'}), ('VSS', {'AVSS', 'DVSS', 'DVSS_DRV'})]:
        if not names <= rails[rail]:
            raise ValueError(f'incomplete PLL supply mapping on {rail}')
    return instances[0]


def check_drc(project):
    """Verify the ECC run and its filled DEF. GDS merge is a separate integrity check."""
    workspace = project / 'impl'
    flow = json.loads((workspace / 'home/flow.json').read_text())
    steps = {step['name']: step for step in flow['steps']}

    def completed(name):
        step = steps.get(name)
        if not step or step['state'] != 'Success':
            raise ValueError(f'ECC {name} did not complete successfully')
        return workspace / step['directory']

    routing, filler, drc = map(completed, ('routing', 'filler', 'drc'))
    routed = json.loads((routing / 'feature/routing.step.json').read_text())['routing']
    if (routed['active_nets_connected'] is not True
            or routed['VR']['within_net_total_violation_num'] != 0
            or routed['VR']['among_net_total_violation_num'] != 0):
        raise ValueError('ECC routing has disconnected nets or unresolved violations')

    layout = filler / 'output/FrameTop_filler.def.gz'
    request = json.loads((drc / 'req.json').read_text())
    if (request['design_source']['step_directory'] != filler.name
            or request['design_source']['attempt_id'] != steps['filler']['resource_observation']['attempt_id']
            or request['attempt_id'] != steps['drc']['resource_observation']['attempt_id']
            or Path(request['inputs']['design']['def']) != layout or not layout.stat().st_size):
        raise ValueError('ECC DRC input does not match the current filled DEF')
    report = drc / 'feature/drc.step.json'
    result = json.loads(report.read_text())
    count = result['drc']['number']
    if result['run']['state'] != 'Success' or type(count) is not int or count != 0:
        raise ValueError(f'ECC DRC did not pass: {count} violations')
    details = drc / 'feature/drc_violations.json.gz'
    with gzip.open(details, 'rt') as stream:
        if json.load(stream) != []:
            raise ValueError('ECC DRC details contradict zero violations')
    checklist = json.loads((drc / 'checklist.json').read_text())
    gates = [c['state'] for c in checklist['checklist'] if c['id'] == 'quality.drc.clean']
    if gates != ['pass']:
        raise ValueError('ECC quality.drc.clean gate did not pass')

    inputs = json.loads((project / 'inputs.json').read_text())
    lock = json.loads((project / 'handoff/tapeout.lock.json').read_text())
    evidence = [layout, report, details, project / 'inputs.json', project / 'handoff/tapeout.lock.json']
    summary = {'violations': count, 'active_nets_connected': True,
               'checked_def': str(layout.relative_to(project))}
    if 'pll' in inputs or 'pll' in lock:
        if (inputs.get('pll') != {'commit': pll.COMMIT, 'files': pll.FILES}
                or lock.get('pll', {}).get('commit') != pll.COMMIT):
            raise ValueError('inconsistent PLL input and handoff records')
        pll.verify(project / 'handoff/pll')
        stats = completed('synthesis') / 'feature/synthesis_stat.json'
        if json.loads(stats.read_text())['design']['num_cells_by_type'].get('PLL_TOP') != 1:
            raise ValueError('ECC synthesis did not preserve one PLL_TOP')
        summary.update(scope='filled_def_with_abstract_pll', pll=check_pll_layout(layout),
                       pll_commit=pll.COMMIT, gds_verified=False)
        evidence.extend([stats, project / 'timing.toml', project / 'ecc.toml'])
    else:
        gds = filler / 'output/FrameTop_filler.gds'
        merge = json.loads((filler / 'output/FrameTop_filler.merge.json').read_text())
        if (merge['status'] != 'complete' or merge['missing_count'] != 0 or merge['merged_count'] <= 0
                or not gds.stat().st_size or digest(gds) != merge['gds_sha256']):
            raise ValueError('Incomplete or inconsistent ECC GDS merge')
        summary.update(merged_definitions=merge['merged_count'], gds=str(gds.relative_to(project)),
                       gds_sha256=merge['gds_sha256'])
    summary['sha256'] = {str(path.relative_to(project)): digest(path) for path in evidence}
    return summary


def implement(ecc, project, stage, *, resume=False):
    """Keep an interrupted DRC run bounded to the same physical milestone."""
    if stage == 'drc':
        summary = project / 'drc-summary.json'
        summary.unlink(missing_ok=True)
    options = ['--resume'] if resume else []
    if stage != 'harden':
        if not resume:
            options.extend(['--from', 'synthesis'])
        options.extend(['--to', stage])
    run(ecc, project, *options, check_signoff=stage == 'harden')
    if stage == 'drc':
        result = check_drc(project)
        summary.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
        scope = 'filled DEF with abstract PLL (GDS excluded)' if 'pll' in result else 'filled DEF'
        print(f'ECC DRC CLEAN: 0 violations on {scope}. Evidence: {summary}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembly', type=Path, default=ROOT / 'integration/assembly.json')
    parser.add_argument('--libraries', type=Path, default=ROOT / 'integration/libraries.json')
    parser.add_argument('--name', default='reference')
    parser.add_argument('--reference-pll', action='store_true')
    parser.add_argument('--placement-density', type=float)
    parser.add_argument('--optimization', choices=('diff_opt', 'timing_optimization'),
                        default='diff_opt')
    parser.add_argument('--stage', default='harden',
                        choices=('check', 'synthesis', 'drc', 'harden', 'status', 'resume', 'signoff'))
    args = parser.parse_args()
    if args.placement_density is not None and not 0.0 < args.placement_density <= 1.0:
        parser.error('placement density must be in (0, 1]')
    ecc, root = environment()
    if not args.name.replace('-', '').replace('_', '').isalnum():
        parser.error('invalid run name')
    project = ROOT / 'build/ecc' / args.name
    if args.stage in ('status', 'resume', 'signoff'):
        if not (project / 'impl/home/flow.json').is_file():
            parser.error(f'missing ECC workspace in {project}')
        if args.stage == 'status':
            print(invoke(ecc, project, 'status', '--workspace', 'impl', '--plain').read_text())
        elif args.stage == 'signoff':
            signoff(ecc, project)
        else:
            recorded = json.loads((project / 'inputs.json').read_text())
            if (digest(Path(ecc)) != recorded['ecc_sha256'] or str(root) != recorded['pdk_root']
                    or pdk_inputs(root) != recorded['pdk']):
                parser.error('ECC or PDK inputs changed. Use a new run name.')
            if 'pll' in recorded:
                pll.verify(project / 'handoff/pll')
            flow = json.loads((project / 'impl/home/flow.json').read_text())
            # ECC persists only the requested step range in this workspace.
            stage = flow['steps'][-1]['name']
            implement(ecc, project, stage, resume=True)
        return
    if project.exists():
        parser.error(f'project already exists: {project}. Use a fresh ECC_RUN or make ecc-resume.')
    inputs = pdk_inputs(root)
    view = initialise(project, ecc, root, inputs)
    config = frame(project, view, args)
    lock = json.loads((project / 'handoff/tapeout.lock.json').read_text())
    views = project / 'handoff/pll' if 'pll' in lock else None
    if views:
        pll.verify(views)
        metadata = json.loads((project / 'inputs.json').read_text())
        metadata['pll'] = {'commit': pll.COMMIT, 'files': pll.FILES}
        (project / 'inputs.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    (project / 'ecc.toml').write_text(config + technology(view, True, pll_views=views))
    invoke(ecc, project, 'version')
    print(invoke(ecc, project, 'check', '--plain').read_text())
    if args.stage == 'check':
        return
    implement(ecc, project, args.stage)
    print(project)


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, EOFError) as error:
        sys.exit(str(error))

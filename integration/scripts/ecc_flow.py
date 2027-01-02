#!/usr/bin/env python3
"""Prepare an ICsprout55 project. ECC owns every implementation and analysis step."""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import bootrom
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
    # Preserve the PDK techfile subdirectories (including preRoute/ and signoff/
    # CapTable trees) without mutating the source PDK tree.
    view = project / 'process'
    tech = view / 'techfile'
    tech.mkdir(parents=True)
    for name in ('IP', 'VERSION', 'prtech', 'pv'):
        (view / name).symlink_to(root / name)
    for source in (root / 'techfile').iterdir():
        (tech / source.name).symlink_to(source)
    return view


def technology(view, chip, mapping_corner='MAX', *, pll_views=None, rom_views=None):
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

    if rom_views:
        lefs.append(str(rom_views / (bootrom.CELL + '.lef')))

    def paths(items):
        return json.dumps([str(view / item) for item in items])

    if chip:
        layouts = layout_files()
        if rom_views:
            layouts.append(str(rom_views / (bootrom.CELL + '.gds')))
        exclusions += '\ngds = ' + paths(layouts)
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
        if rom_views:
            libs.append(str(rom_views / f'{bootrom.CELL}_{bootrom.CORNERS[name]}.lib'))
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


def placement_profile(physical, density=None):
    """Select the placement target independently of die and core geometry."""
    if density is None:
        density = 0.55
    if not 0.0 < density <= 1.0:
        raise ValueError('placement density must be in (0, 1]')
    section = '[params.step.placement.place]'
    if physical.count(section) != 1:
        raise ValueError('missing or duplicate placement section')
    return physical.replace(section, f'{section}\ntarget_density = {density}')


def verify_rom(project, inputs):
    lock = json.loads((project / 'handoff/tapeout.lock.json').read_text())
    if (lock.get('management', {}).get('rom') != bootrom.contract()
            or inputs.get('rom') != bootrom.verify(project / 'rom')
            or (project / 'handoff/management/control.romcode').read_bytes() != bootrom.image()):
        raise ValueError('Management ROM differs from the ECC input record or handoff')


def check_rom_cell(stats):
    cells = json.loads(stats.read_text())['design']['num_cells_by_type']
    if cells.get(bootrom.CELL) != 1:
        raise ValueError(f'ECC synthesis must preserve exactly one {bootrom.CELL}')


def check_synthesis(workspace):
    # ECC may complete mapping despite an invalid SDC and omit the STA
    # reports. Preserve real negative slack as a diagnostic.
    step = load_steps(workspace)['synthesis']
    if step['state'] != 'Success':
        raise ValueError('ECC synthesis did not complete successfully')
    feature = workspace / step['directory'] / 'feature'
    check_rom_cell(feature / 'synthesis_stat.json')
    sta = feature / 'post_synthesis'
    qor = json.loads((sta / 'qor_summary.json').read_text())
    paths = json.loads((sta / 'timing_paths.json').read_text())['paths']
    for check in ('setup', 'hold'):
        if (not math.isfinite(qor['summary'][check]['wns'])
                or not any(p['analysis_type'] == check for p in paths)):
            raise ValueError(f'missing or invalid post-synthesis {check} timing')
    return qor['summary']


def frame(project, view, args):
    from export_tapeout import export, libraries
    src = export(ROOT, args.assembly, project / 'handoff', libraries(ROOT, args.libraries),
                 reference_pll=getattr(args, 'reference_pll', False))
    lock = json.loads((src / 'tapeout.lock.json').read_text())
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
    physical = placement_profile((CONFIG / 'frame.toml').read_text(),
                                 getattr(args, 'placement_density', None))
    timing = project / 'timing.toml'
    # A primary root on the REFCLK sink would make ECC trace through
    # the arc-less macro and claim CKOUT1 twice. Only CKOUT1 launches
    # a second tree. The portable SDC also models REFCLK.
    period = 1e9 / lock['pll']['timing']['hz']
    clocks = f"create_clock -name pll_out -period {period:.9f} [get_pins u_pll/CKOUT1]\n"
    marker = "create_clock -name frame_clock -period 20.0 [get_ports clock]\n"
    text = timing.read_text()
    if text.count(marker) != 1:
        raise ValueError("PLL requires a 50 MHz board clock")
    timing.write_text(text.replace(marker, marker + clocks))
    # PLL supply domains are reserved for the chip-level power plan.
    return f'''[design]
name = "FrameTop"
top = "FrameTop"
rtl = ["filelist.f"]
sdc = "timing.toml"

[flow]
preset = "rtl2gds"
lec_engine = "kepler_formal"
max_parallel_steps = 3
''' + physical.replace('@IO_DEFINITION@', str(project / 'io.json')).replace(
        '@RC_TECH@', str(view / 'techfile/tech/ICsprout55_RCworst.tech'))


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


def check_rom_layout(layout):
    """Require a placed management ROM and every signal pin in the DEF."""
    instance = bootrom.contract()['instance'].replace('/', '.')
    rows, pins = [], set()
    with gzip.open(layout, 'rt') as stream:
        for line in stream:
            if bootrom.CELL in line:
                rows.append(line.strip())
            if instance in line:
                pins.update(re.findall(r'\( ' + re.escape(instance) + r' (\S+) \)', line))
    if len(rows) != 1 or not re.match(
            rf'- {re.escape(instance)} {bootrom.CELL}\s+\+ (?:FIXED|PLACED) ', rows[0]):
        raise ValueError('expected one placed management ROM')
    expected = {'CEB', 'CLK', 'MARE'}
    for bus, width in [('Q', 32), ('A', 8), ('MAR', 4)]:
        expected.update(f'{bus}[{i}]' for i in range(width))
    if expected - pins:
        raise ValueError(f'missing ROM signal pins: {sorted(expected - pins)}')
    return rows[0]


def check_pll_layout(layout, *, supplies='unconnected'):
    """Cross-check one placed PLL and its logical pin associations in ECC's DEF."""
    instances = []
    pins = set()
    rails = {'VDD': set(), 'VSS': set()}
    supply_pins = {'AVDD', 'DVDD', 'DVDD_DRV', 'AVSS', 'DVSS', 'DVSS_DRV'}
    with gzip.open(layout, 'rt') as stream:
        for line in stream:
            if 'PLL_TOP' in line:
                instances.append(line.strip())
            if '( u_pll ' in line:
                pins.update(re.findall(r'\( u_pll (\S+) \)', line))
            if supplies == 'unconnected' and supply_pins.intersection(
                    re.findall(r'\(\s*(?:\*|u_pll)\s+(\S+)\s*\)', line)):
                raise ValueError('unexpected PLL supply connection in the filled DEF')
            if line.startswith(('- VDD ', '- VSS ')):
                rails[line.split()[1]].update(re.findall(r'\( (?:\*|u_pll) (\S+) \)', line))
    if len(instances) != 1 or not re.match(r'- u_pll PLL_TOP\s+\+ (?:FIXED|PLACED) ', instances[0]):
        raise ValueError('expected one placed PLL_TOP u_pll in the filled DEF')
    expected = {'REFCLK', 'CKOUT1', 'EN', 'BP', 'SELECT', 'OD[0]', 'OD[1]'}
    expected.update(f'N[{i}]' for i in range(8))
    if expected - pins:
        raise ValueError(f'missing PLL signal pins: {sorted(expected - pins)}')
    if supplies == 'shared':
        for rail, names in [('VDD', {'AVDD', 'DVDD', 'DVDD_DRV'}), ('VSS', {'AVSS', 'DVSS', 'DVSS_DRV'})]:
            if not names <= rails[rail]:
                raise ValueError(f'incomplete PLL supply mapping on {rail}')
    elif supplies != 'unconnected':
        raise ValueError('unknown PLL supply contract')
    return instances[0]


def load_steps(workspace):
    steps = json.loads((workspace / 'home/flow.json').read_text())['steps']
    if len({s['name'] for s in steps}) != len(steps):
        raise ValueError('duplicate ECC steps')
    return {s['name']: s for s in steps}


def check_rdl_contacts(layout):
    """Check horizontal RDL stripes in both shorthand and expanded DEF dialects."""
    stripes = {'VDD': [], 'VSS': []}
    vias = {net: set() for net in stripes}
    net = None
    with gzip.open(layout, 'rt') as stream:
        for line in stream:
            if line.startswith('SPECIALNETS '):
                break
        else:
            raise ValueError('missing SPECIALNETS in ECC floorplan')
        for line in stream:
            line = line.strip()
            if line.startswith('END SPECIALNETS'):
                break
            if line.startswith('- '):
                net = line.split()[1]
            # Expanded DEF dialects write RV vias on the lower layer and
            # expand the second Y coordinate. Ignore unrelated T4M2 routes.
            if net not in stripes or ' STRIPE ' not in line or not (
                    ' RDL ' in line or (' T4M2 ' in line and ' RV_' in line)):
                continue
            match = re.fullmatch(
                r'(?:NEW|\+ ROUTED) (?:RDL|T4M2) (\d+) \+ SHAPE STRIPE \( (\d+) (\d+) \) (.+)',
                line)
            if not match:
                raise ValueError(f'unrecognized {net} RDL geometry: {line.strip()}')
            width, x, y = map(int, match.groups()[:3])
            end = match[4]
            if width == 0 and end.startswith('RV_'):
                vias[net].add((x, y))
            elif width > 0 and (segment := re.fullmatch(rf'\( (\d+) (?:\*|{y}) \)', end)):
                other = int(segment[1])
                stripes[net].append((min(x, other), max(x, other), y))
            else:
                raise ValueError(f'unrecognized {net} RDL stripe: {line.strip()}')
        else:
            raise ValueError('incomplete SPECIALNETS in ECC floorplan')
    for net, spans in stripes.items():
        if not spans:
            raise ValueError(f'missing {net} RDL stripes')
        for left, right, y in spans:
            if not any(row == y and left <= x <= right for x, row in vias[net]):
                raise ValueError(f'{net} RDL stripe without via at y={y}, x={left}..{right}')
    return {net: len(spans) for net, spans in stripes.items()}


def check_floorplan(project):
    workspace = project / 'impl'
    steps = load_steps(workspace)
    stats = workspace / steps['synthesis']['directory'] / 'feature/synthesis_stat.json'
    step = steps['post_floorplan']
    if step['state'] != 'Success':
        raise ValueError('ECC post_floorplan did not complete successfully')
    directory = workspace / step['directory']
    layout = directory / 'output/FrameTop_post_floorplan.def.gz'
    log = directory / 'log/post_floorplan.log'
    text = log.read_text()
    if 'PG stripe has no physical contact' in text:
        raise ValueError('ECC reported a PG stripe without physical contact')
    if not re.search(r'IO core PG: [1-9]\d* connected ports, 0 unresolved ports\b', text):
        raise ValueError('missing or incomplete ECC IO core PG connections')
    sta = stats.parent / 'post_synthesis'
    evidence = [layout, log, stats, sta / 'qor_summary.json', sta / 'timing_paths.json',
                project / 'inputs.json', project / 'ecc.toml',
                project / 'timing.toml', project / 'handoff/tapeout.lock.json']
    return {'pll': check_pll_layout(layout), 'rom': check_rom_layout(layout),
            'rdl_stripes_with_vias': check_rdl_contacts(layout),
            'sha256': {str(p.relative_to(project)): digest(p) for p in evidence}}


def check_routing(routing):
    """Verify clean detailed routing from analysis/telemetry.json and/or analysis/qor_metrics.json."""
    telemetry_path = routing / 'analysis/telemetry.json'
    qor_path = routing / 'analysis/qor_metrics.json'
    evidence = []
    verified_zero = False

    def is_zero_int(value):
        return type(value) is int and value == 0

    def is_zero_number(value):
        return (
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(value)
            and value == 0
        )

    if telemetry_path.is_file():
        data = json.loads(telemetry_path.read_text())
        if not isinstance(data, dict):
            raise ValueError('invalid ECC routing telemetry')
        stopped_after = data.get('stopped_after')
        if (
            data.get('cancelled') is True
            or data.get('ok') is False
            or bool(data.get('failure_reason'))
            or (
                data.get('completed') is not True
                and not (data.get('ok') is True and stopped_after == 'detailed_route')
            )
        ):
            raise ValueError('ECC routing telemetry did not complete cleanly')
        rows = data.get('stages', [])
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError('invalid ECC routing telemetry stages')
        merged = dict(rows[-1]) if rows else {}
        merged.update({k: v for k, v in data.items() if v is not None})
        terminal = data.get('terminal_stage') or merged.get('stage')
        if terminal and terminal != 'detailed_route':
            raise ValueError(f'ECC routing stopped at {terminal!r}, expected detailed_route')
        if 'dr_drc_clean' in merged and merged['dr_drc_clean'] is not None:
            if merged['dr_drc_clean'] is not True:
                raise ValueError('ECC routing has unresolved violations')
        counts = {}
        for key in ('dr_total_violations', 'dr_within_net_violations', 'dr_among_net_violations'):
            if key in merged and merged[key] is not None:
                if not is_zero_int(merged[key]):
                    raise ValueError('ECC routing has unresolved violations')
                counts[key] = merged[key]
        if (
            'dr_total_violations' in counts
            or {'dr_within_net_violations', 'dr_among_net_violations'} <= counts.keys()
        ):
            verified_zero = True
        evidence.append(telemetry_path)

    if qor_path.is_file():
        qor = json.loads(qor_path.read_text())
        if (
            not isinstance(qor, dict)
            or qor.get('schema_version') != 3
            or not isinstance(qor.get('metrics'), list)
        ):
            raise ValueError('invalid ECC routing qor_metrics.json')
        values = {}
        for row in qor['metrics']:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str):
                raise ValueError('invalid ECC routing qor metric record')
            metric_id = row['id']
            value = row.get('value')
            if metric_id in values and values[metric_id] != value:
                raise ValueError(f'conflicting duplicate routing metric {metric_id}')
            values[metric_id] = value
        if 'routing_active_nets_connected' in values:
            active = values['routing_active_nets_connected']
            if active not in (True, 1, 1.0):
                raise ValueError('ECC routing has disconnected nets or unresolved violations')
        for metric_id in (
            'route_dr_total_violation_count',
            'routing_vr_within_net_total_violation_num',
            'routing_vr_among_net_total_violation_num',
        ):
            if metric_id in values:
                if not is_zero_number(values[metric_id]):
                    raise ValueError('ECC routing has unresolved violations')
        if (
            'route_dr_total_violation_count' in values
            or {
                'routing_vr_within_net_total_violation_num',
                'routing_vr_among_net_total_violation_num',
            }
            <= values.keys()
        ):
            verified_zero = True
        evidence.append(qor_path)

    if not evidence or not verified_zero:
        raise ValueError('missing verified zero routing violations in analysis/telemetry.json or analysis/qor_metrics.json')
    return evidence


def filled_inputs(workspace, steps):
    step = steps['filler']
    if step['state'] != 'Success':
        raise ValueError('ECC filler did not complete successfully')
    files = {}
    for suffix in ('def.gz', 'v.gz'):
        path = workspace / step['directory'] / 'output' / f'FrameTop_filler.{suffix}'
        if not path.stat().st_size:
            raise ValueError(f'empty ECC filler output: {path}')
        files[path.name] = digest(path)
    return {'workspace': workspace.name, 'directory': step['directory'],
            'attempt_id': step['resource_observation']['attempt_id'], 'sha256': files}


def run_to_drc(ecc, project, resume):
    """Bound both ECC calls to the persisted flow. Freeze inputs before LVS and DRC."""
    workspace = project / 'impl'
    if not resume:
        invoke(ecc, project, 'workspace', 'create', 'impl', '--from', 'synthesis', '--to', 'drc', '--plain')
    steps = load_steps(workspace)
    if list(steps)[-3:] != ['filler', 'lvs', 'drc']:
        raise ValueError('expected a bounded ECC workspace ending in filler, lvs, drc')
    if steps['filler']['state'] != 'Success':
        run(ecc, project, '--resume', '--to', 'filler')
        steps = load_steps(workspace)
    frozen = project / 'drc-inputs.json'
    current = filled_inputs(workspace, steps)
    if frozen.exists():
        if json.loads(frozen.read_text()) != current:
            raise ValueError('ECC filled inputs changed since capture. Use a fresh ECC_RUN.')
    else:
        if any(steps[n]['state'] != 'Unstart' for n in ('lvs', 'drc')):
            raise ValueError('missing pre-check filler digests. Use a fresh ECC_RUN.')
        with frozen.open('x') as stream:
            json.dump(current, stream, indent=2, sort_keys=True)
            stream.write('\n')
    if any(steps[n]['state'] != 'Success' for n in ('lvs', 'drc')):
        run(ecc, project, '--resume', '--to', 'drc')


def check_lvs(report, details):
    data = json.loads(report.read_text())
    with gzip.open(details, 'rt') as stream:
        full = json.load(stream)
    for key in ('entity', 'connectivity', 'violation_count', 'violations'):
        if data[key] != full[key]:
            raise ValueError(f'ECC LVS details disagree on {key}')
    if (data['run']['state'] != 'Success' or type(data['violation_count']) is not int
            or data['violation_count'] != 0 or data['violations'] != []
            or data['violations_truncated'] is not False):
        raise ValueError('ECC LVS has violations or incomplete results')
    entities = data['entity']
    if (sorted(row['entity'] for row in entities) != ['IO(without pg)', 'Instance', 'Net']
            or any(row['difference'] != 0 or row['netlist'] != row['def'] for row in entities)):
        raise ValueError('ECC LVS entity count mismatch')
    totals = {}
    for row in data['connectivity']:
        name = row['connectivity']
        counts = [row[k]['count'] for k in ('connected', 'open', 'short')]
        if (name in totals or type(row['total']) is not int or row['total'] <= 0
                or any(type(n) is not int for n in counts) or counts != [row['total'], 0, 0]):
            raise ValueError(f'ECC LVS connectivity failed for {name}')
        totals[name] = row['total']
    if set(totals) != {'Routing', 'Power VDD', 'Power VSS'}:
        raise ValueError('missing or unexpected ECC LVS connectivity groups')
    return totals


def check_drc(project, *, workspace_name='impl', archived=None):
    """Verify one implementation. Archived runs require their prior DEF digest."""
    if not re.fullmatch(r'[A-Za-z0-9_-]+', workspace_name):
        raise ValueError('invalid ECC workspace name')
    workspace = project / workspace_name
    steps = load_steps(workspace)
    if workspace_name != 'impl':
        registry = json.loads((project / 'project.json').read_text())['workspaces']
        branch, = [w for w in registry if w['workspace_id'] == workspace_name]
        fork = branch['branch_from']
        if fork['source_workspace_id'] != 'impl' or Path(branch['workspace_path']) != workspace:
            raise ValueError('unexpected ECC branch origin')
        parent = load_steps(project / 'impl')
        split = list(parent).index(fork['source_step'])
        if list(steps) != list(parent)[split:]:
            raise ValueError('unexpected ECC branch steps')
        inherited = dict(list(parent.items())[:split])
        for step in inherited.values():
            output = Path(step['directory']) / 'output'
            originals = list((project / 'impl' / output).glob('FrameTop*gz'))
            if step['state'] != 'Success' or not originals or any(
                    digest(src) != digest(workspace / output / src.name) for src in originals):
                raise ValueError('ECC branch differs from its source workspace')
        steps = inherited | steps

    def completed(name):
        step = steps.get(name)
        if not step or step['state'] != 'Success':
            raise ValueError(f'ECC {name} did not complete successfully')
        return workspace / step['directory']

    routing, filler, lvs, drc = map(completed, ('routing', 'filler', 'lvs', 'drc'))
    routing_evidence = check_routing(routing)

    layout = filler / 'output/FrameTop_filler.def.gz'
    netlist = filler / 'output/FrameTop_filler.v.gz'
    current = filled_inputs(workspace, steps)
    if archived is None:
        if current != json.loads((project / 'drc-inputs.json').read_text()):
            raise ValueError('ECC filled DEF or Verilog differs from the pre-check digest')
    else:
        previous = json.loads(archived.read_text())
        key = str(layout.relative_to(project))
        if previous['checked_def'] != key or previous['sha256'][key] != current['sha256'][layout.name]:
            raise ValueError('ECC DEF differs from the archived summary')
    evidence = [layout, netlist, *routing_evidence]
    if archived is None:
        evidence.append(project / 'drc-inputs.json')
    for name, step in [('lvs', lvs), ('drc', drc)]:
        request = json.loads((step / 'req.json').read_text())
        design = request['inputs']['design']
        if (request['design_source']['step_directory'] != filler.name
                or request['design_source']['attempt_id'] != current['attempt_id']
                or request['attempt_id'] != steps[name]['resource_observation']['attempt_id']
                or Path(design['def']) != layout or Path(design['verilog']) != netlist):
            raise ValueError(f'ECC {name} input does not match the current filler outputs')
        checklist = json.loads((step / 'checklist.json').read_text())
        gate = f'quality.{name}.clean'
        if [c['state'] for c in checklist['checklist'] if c['id'] == gate] != ['pass']:
            raise ValueError(f'ECC {gate} gate did not pass')
        evidence.extend([step / 'req.json', step / 'checklist.json'])
    lvs_report = lvs / 'feature/lvs.step.json'
    lvs_details = lvs / 'feature/lvs_detail.json.gz'
    connected = check_lvs(lvs_report, lvs_details)
    evidence.extend([lvs_report, lvs_details])
    report = drc / 'feature/drc.step.json'
    result = json.loads(report.read_text())
    count = result['drc']['number']
    if result['run']['state'] != 'Success' or type(count) is not int or count != 0:
        raise ValueError(f'ECC DRC did not pass: {count} violations')
    details = drc / 'feature/drc_violations.json.gz'
    with gzip.open(details, 'rt') as stream:
        if json.load(stream) != []:
            raise ValueError('ECC DRC details contradict zero violations')

    inputs = json.loads((project / 'inputs.json').read_text())
    lock = json.loads((project / 'handoff/tapeout.lock.json').read_text())
    evidence.extend([report, details, project / 'inputs.json', project / 'handoff/tapeout.lock.json'])
    summary = {'violations': count, 'routing_violations': 0, 'lvs_connected': connected,
               'input_binding': 'precheck' if archived is None else 'archived_def',
               'workspace': workspace_name,
               'checked_def': str(layout.relative_to(project))}
    if 'rom' in inputs or 'rom' in lock.get('management', {}):
        verify_rom(project, inputs)
        check_rom_cell(completed('synthesis') / 'feature/synthesis_stat.json')
        summary['management_rom'] = bootrom.contract()
        summary['rom_placement'] = check_rom_layout(layout)
    if 'pll' in inputs or 'pll' in lock:
        if (inputs.get('pll') != {'commit': pll.COMMIT, 'files': pll.FILES}
                or lock.get('pll', {}).get('commit') != pll.COMMIT):
            raise ValueError('inconsistent PLL input and handoff records')
        pll.verify(project / 'handoff/pll')
        stats = completed('synthesis') / 'feature/synthesis_stat.json'
        if json.loads(stats.read_text())['design']['num_cells_by_type'].get('PLL_TOP') != 1:
            raise ValueError('ECC synthesis did not preserve one PLL_TOP')
        supplies = lock['pll'].get('supplies', 'shared')
        summary.update(scope='filled_def_with_abstract_pll', pll=check_pll_layout(layout, supplies=supplies),
                       pll_commit=pll.COMMIT, gds_verified=False)
        if 'supplies' in lock['pll']:
            summary['pll_supplies'] = supplies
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
    if any(summary['sha256'][str(path.relative_to(project))] != current['sha256'][path.name]
           for path in (layout, netlist)):
        raise ValueError('ECC filler outputs changed during verification')
    return summary


def implement(ecc, project, stage, *, resume=False):
    """Keep an interrupted DRC run bounded to the same physical milestone."""
    if stage == 'drc':
        summary = project / 'drc-summary.json'
        summary.unlink(missing_ok=True)
        run_to_drc(ecc, project, resume)
        result = check_drc(project)
        summary.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
        scope = 'filled DEF with abstract PLL (GDS excluded)' if 'pll' in result else 'filled DEF'
        print(f'ECC DRC CLEAN: 0 violations on {scope}. Evidence: {summary}')
        return
    if stage == 'post_floorplan':
        (project / 'floorplan-summary.json').unlink(missing_ok=True)
    options = ['--resume'] if resume else []
    if stage != 'harden':
        if not resume:
            options.extend(['--from', 'synthesis'])
        options.extend(['--to', stage])
    run(ecc, project, *options, check_signoff=stage == 'harden')
    if stage in ('synthesis', 'post_floorplan', 'harden'):
        timing = check_synthesis(project / 'impl')
        print('ECC post-synthesis WNS (ns):', {k: timing[k]['wns'] for k in ('setup', 'hold')})
    if stage == 'post_floorplan':
        summary = check_floorplan(project)
        (project / 'floorplan-summary.json').write_text(json.dumps(summary, indent=2) + '\n')
        print('ECC floorplan checks passed:', summary['rdl_stripes_with_vias'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembly', type=Path, default=ROOT / 'integration/assembly.json')
    parser.add_argument('--libraries', type=Path, default=ROOT / 'integration/libraries.json')
    parser.add_argument('--name', default='reference')
    parser.add_argument('--reference-pll', action='store_true')
    parser.add_argument('--placement-density', type=float)
    parser.add_argument('--workspace', default='impl')
    parser.add_argument('--archived-summary', type=Path)
    parser.add_argument('--stage', default='harden',
                        choices=('check', 'synthesis', 'post_floorplan', 'drc',
                                 'harden', 'status', 'resume', 'signoff', 'audit'))
    args = parser.parse_args()
    if args.placement_density is not None and not 0.0 < args.placement_density <= 1.0:
        parser.error('placement density must be in (0, 1]')
    ecc, root = environment()
    if not args.name.replace('-', '').replace('_', '').isalnum():
        parser.error('invalid run name')
    project = ROOT / 'build/ecc' / args.name
    if args.stage == 'audit':
        print(json.dumps(check_drc(project, workspace_name=args.workspace,
                                   archived=args.archived_summary), indent=2, sort_keys=True))
        return
    if args.workspace != 'impl' or args.archived_summary:
        parser.error('workspace and archived summary options are only valid for audit')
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
            verify_rom(project, recorded)
            if 'pll' in recorded:
                pll.verify(project / 'handoff/pll')
            flow = json.loads((project / 'impl/home/flow.json').read_text())
            # ECC persists only the requested step range in this workspace.
            stage = flow['steps'][-1]['name']
            implement(ecc, project, stage, resume=True)
        return
    if project.exists():
        parser.error(f'project already exists: {project}. Use a fresh ECC_RUN or make ecc-resume.')
    # Reject missing or mismatched firmware before allocating the run directory.
    bootrom.verify(bootrom.source())
    inputs = pdk_inputs(root)
    view = initialise(project, ecc, root, inputs)
    config = frame(project, view, args)
    views = pll.verify(project / 'handoff/pll')
    metadata = json.loads((project / 'inputs.json').read_text())
    metadata['pll'] = {'commit': pll.COMMIT, 'files': pll.FILES}
    rom_views = project / 'rom'
    metadata['rom'] = bootrom.stage(rom_views)
    verify_rom(project, metadata)
    (project / 'inputs.json').write_text(json.dumps(metadata, indent=2, sort_keys=True) + '\n')
    (project / 'ecc.toml').write_text(config + technology(view, True, pll_views=views, rom_views=rom_views))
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

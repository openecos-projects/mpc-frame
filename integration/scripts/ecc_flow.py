#!/usr/bin/env python3
"""Prepare an ICsprout55 project. ECC owns every implementation and analysis step."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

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


def technology(view, chip, mapping_corner='MAX'):
    # Retain the v2 exclusions and restrict clock gating to the explicit RTL
    # instances. ECC CTS rejects the automatically gated single-sink domains.
    excluded = ['BENCX*', 'DFFSRQX*', 'DFFSRX*', '*AO222*', '*2BB2*', '*AOI222*',
                '*AOI33*', '*OA222*', '*OAI222*', '*OAI33*', '*NOR4*', 'ICG*', 'CKGT*']
    exclusions = 'dont_use = ' + json.dumps(excluded) if chip else ''
    lefs = [cell(vt, 'lef', 'basic.lef') for vt in LIBS]
    if chip:
        lefs.append('IP/IO/lef/IC055L_GPIO3P3V_CDG_6M.lef')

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


def frame(project, view, args):
    from export_tapeout import export, libraries
    src = export(ROOT, args.assembly, project / 'handoff', libraries(ROOT, args.libraries))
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
    physical = (CONFIG / 'frame.toml').read_text()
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--assembly', type=Path, default=ROOT / 'integration/assembly.json')
    parser.add_argument('--libraries', type=Path, default=ROOT / 'integration/libraries.json')
    parser.add_argument('--name', default='reference')
    parser.add_argument('--optimization', choices=('diff_opt', 'timing_optimization'),
                        default='diff_opt')
    parser.add_argument('--stage', default='harden',
                        choices=('check', 'synthesis', 'harden', 'status', 'resume', 'signoff'))
    args = parser.parse_args()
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
            flow = json.loads((project / 'impl/home/flow.json').read_text())
            full = any(step['name'] == 'harden' for step in flow['steps'])
            run(ecc, project, '--resume', check_signoff=full)
        return
    if project.exists():
        parser.error(f'project already exists: {project}. Use a fresh ECC_RUN or make ecc-resume.')
    inputs = pdk_inputs(root)
    view = initialise(project, ecc, root, inputs)
    config = frame(project, view, args)
    (project / 'ecc.toml').write_text(config + technology(view, True))
    invoke(ecc, project, 'version')
    print(invoke(ecc, project, 'check', '--plain').read_text())
    if args.stage == 'check':
        return
    options = [] if args.stage == 'harden' else ['--from', 'synthesis', '--to', args.stage]
    run(ecc, project, *options, check_signoff=args.stage == 'harden')
    print(project)


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))

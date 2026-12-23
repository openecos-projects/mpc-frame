#!/usr/bin/env python3
"""Export a relocatable ICS55 v2 FrameTop logical handoff to the team backend."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

from integrate import assembly, generate, libraries
from mpc_macro.macro_contract import MacroError, read_json, write_json
from mpc_macro.svtools import DECLARATIONS, declarations, parse_group, parse_text, syntax
from technology import STANDARD_LIBRARY, io_declarations, library_text


PDK_VERSION = 'ics55-v2'
STANDARD_MODELS = tuple(f'models/ICsprout55_9T{variant}_basic.v' for variant in ('HVT', 'LVT', 'SVT'))
IO_MODEL = 'models/IC055L_GPIO3P3V_CDG.v'


def checked_technology(root: Path, available: dict) -> dict[str, bytes]:
    tech = root / 'integration/technology/cx55'
    provenance = read_json(tech / 'provenance.json')
    if (provenance.get('standard_cell_version') != PDK_VERSION
            or not isinstance(provenance.get('files'), dict)
            or set(provenance['files']) != {*STANDARD_MODELS, IO_MODEL}):
        raise MacroError('ICS55 v2 provenance must identify the IO model and all three 9T libraries')
    models = {}
    for name in (*STANDARD_MODELS, IO_MODEL):
        record = provenance['files'][name]
        data = (tech / name).read_bytes()
        if (not isinstance(record, dict) or hashlib.sha256(data).hexdigest() != record.get('sha256')
                or record.get('version') != PDK_VERSION):
            raise MacroError(f'original model hash/version mismatch: {name}')
        models[name] = data
    # The dependency label alone cannot prove which models were configured.
    text = library_text(tech, {'name': STANDARD_LIBRARY, 'sources': list(STANDARD_MODELS),
                               'functional': True})
    if available.get(STANDARD_LIBRARY) != (hashlib.sha256(text.encode()).hexdigest(), text):
        raise MacroError('configured ICS55 library differs from the recorded 9T functional models')
    return models


def export(root: Path, manifest: Path, output: Path, available: dict) -> Path:
    if output.is_symlink():
        raise MacroError('tapeout output must not be a symlink')
    root, output = root.resolve(), output.resolve()
    if not any(output != root / directory and output.is_relative_to(root / directory)
               for directory in ('build', 'dist')):
        raise MacroError('tapeout output must be a child of dist/ or build/')
    if output.exists():
        raise MacroError(f'tapeout output already exists; choose a new TAPEOUT_OUTPUT: {output}')
    resolved = assembly(root, manifest, available)
    config, entries, assembly_libraries = resolved
    used = dict(assembly_libraries)
    standard = STANDARD_LIBRARY
    if standard not in available:
        raise MacroError(f'ICS55 v2 export requires library {standard}')
    originals = checked_technology(root, available)
    used[standard] = available[standard]
    # Detect collisions with the frame's process library before writing a handoff.
    declared = set()
    for _, text in used.values():
        names = set(declarations(parse_text(text), allow_udp=True))
        if declared & names:
            raise MacroError(f'duplicate process/library definitions: {sorted(declared & names)}')
        declared |= names
    io_names = io_declarations(originals[IO_MODEL])
    if declared & io_names:
        raise MacroError(f'duplicate IO/library definitions: {sorted(declared & io_names)}')
    declared |= io_names
    output.parent.mkdir(parents=True, exist_ok=True)
    (root / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.tapeout-', dir=output.parent) as tmp, \
            tempfile.TemporaryDirectory(prefix='.handoff-assembly-', dir=root / 'build') as generated_tmp:
        staging = Path(tmp) / 'export'
        staging.mkdir()
        generated = Path(generated_tmp) / 'assembly'
        generate(root, manifest, generated, available, resolved=resolved)

        def copy(source: Path, relative: str) -> str:
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            return relative

        copy(generated / 'FrameMacroInstances.svh', 'rtl/FrameMacroInstances.svh')
        common = ['+define+FRAME_CX55', '+incdir+rtl']
        for name in ('FrameClockGate', 'FrameDesignControl', 'DesignIoMux', 'FramePads'):
            common.append(copy(root / f'integration/rtl/{name}.sv', f'rtl/{name}.sv'))
        if config['reference']:
            common.append('+define+FRAME_USE_REFERENCE')
            hw = root / 'integration/reference/hw'
            # The simulation list owns the reference sources. Exclude external
            # device models and keep real controllers / on-chip RTL memories.
            for line in (hw / 'filelist/verilator.f').read_text().splitlines():
                if not line.strip():
                    continue
                if line == '../../build/generated/soc_pkg.sv':
                    relative = 'reference/generated/soc_pkg.sv'
                    result = subprocess.run(
                        [sys.executable, str(root / 'integration/reference/scripts/gen_soc_pkg.py'),
                         '--output', str(staging / relative)], capture_output=True, text=True)
                    if result.returncode:
                        raise MacroError(f'reference package generation failed: {result.stderr.strip()}')
                    common.append(relative)
                elif line.startswith('+define+'):
                    common.append(line)
                elif line.startswith('+incdir+'):
                    relative = line.removeprefix('+incdir+../../hw/')
                    common.append('+incdir+reference/' + relative)
                else:
                    relative = line.removeprefix('../../hw/')
                    if relative in {'ip/flash/model/flash.v', 'ip/psram/model/esp_psram64h/ESP_PSRAM64H.sv'}:
                        continue
                    common.append(copy(hw / relative, 'reference/' + relative))
            # The legacy UART/SPI use .v filenames for include-only headers.
            for header in [*hw.rglob('*.svh'), *hw.rglob('*.vh'), *hw.rglob('*defines.v')]:
                copy(header, 'reference/' + header.relative_to(hw).as_posix())
            for license_file in hw.rglob('LICENSE'):
                copy(license_file, 'reference/' + license_file.relative_to(hw).as_posix())
            common.append(copy(root / 'integration/rtl/ReferenceDesign0.sv', 'rtl/ReferenceDesign0.sv'))

        sim, synth = list(common), ['+define+SYNTHESIS', *common]
        seen = set()
        lock_slots = []
        for entry in entries:
            uid, cell = entry['uid'], entry['cell']
            path = f'macros/{uid}/' + entry['metadata']['views'][entry['view']]
            lock_slots.append({key: entry[key] for key in ('slot', 'artifact', 'uid', 'cell', 'view')} | {'source': path})
            if uid in seen:
                continue
            seen.add(uid)
            source = entry['directory'] / entry['metadata']['views'][entry['view']]
            if entry['view'] == 'rtl':
                # Use the private copy with isolated internal RTL definitions.
                source = generated / f'rtl-{uid}.sv'
                sim.append(copy(source, path))
                synth.append(path)
            else:
                sim.append(copy(source, path))
                synth.append(copy(generated / f'blackbox-{uid}.sv', f'macros/{uid}/blackbox.sv'))

        # Real reference sources and process libraries join only at this handoff.
        # Check all definitions, including unused ones, before publishing it.
        group = {'sources': [line for line in common if not line.startswith('+')],
                 'include_dirs': [line.removeprefix('+incdir+') for line in common if line.startswith('+incdir+')],
                 'defines': {line.removeprefix('+define+'): None for line in common if line.startswith('+define+')}}
        # Reference contains legacy defparam; collect definitions without the
        # public macro language restrictions.
        frame_names = {'FrameTop'}
        def collect_frame_name(node):
            if (isinstance(node, syntax.SyntaxNode) and node.kind in DECLARATIONS
                    and node.parent is not None
                    and node.parent.kind == syntax.SyntaxKind.CompilationUnit):
                name = node.header.name.valueText
                if name in frame_names:
                    raise MacroError(f'duplicate frame definition: {name}')
                frame_names.add(name)
        parse_group(staging, group).root.visit(collect_frame_name)
        if declared & frame_names:
            raise MacroError(f'frame/library definition collision: {sorted(declared & frame_names)}')
        declared |= frame_names
        for path in dict.fromkeys(e['source'] for e in lock_slots):
            names = set(declarations(parse_text((staging / path).read_text())))
            if declared & names:
                raise MacroError(f'handoff definition collision in {path}: {sorted(declared & names)}')
            declared |= names

        tech = root / 'integration/technology/cx55'
        (staging / 'models').mkdir()
        (staging / IO_MODEL).write_bytes(originals[IO_MODEL])
        sim.append(IO_MODEL)
        for name, (_, text) in sorted(used.items()):
            relative = f'models/{name}.sv'
            (staging / relative).write_text(text)
            sim.append(relative)
        top = copy(root / 'integration/rtl/FrameTop.sv', 'rtl/FrameTop.sv')
        for name, lines in (('simulation.f', sim), ('synthesis.f', synth)):
            (staging / name).write_text('\n'.join([*lines, top]) + '\n')
        copy(tech / 'cells.blackbox.sv', 'checks/cells.blackbox.sv')
        (staging / 'elaboration.f').write_text('-F synthesis.f\nchecks/cells.blackbox.sv\n')
        copy(tech / 'FrameTop.sdc', 'constraints/FrameTop.sdc')
        copy(tech / 'provenance.json', 'provenance.json')
        copy(tech / 'models/LICENSE', 'models/LICENSE')
        # Retain original model bytes for provenance; only functional models
        # are compiled by this framework.
        (staging / 'models/original').mkdir()
        for name in STANDARD_MODELS:
            (staging / 'models/original' / Path(name).name).write_bytes(originals[name])
        # Backend tools may use this after read/link to preserve direct macro instances.
        preserved = [f'u_macro_{e["slot"]}' for e in entries if e['view'] == 'netlist']
        (staging / 'constraints/preserve_macros.tcl').write_text(
            '# Source after read/link, before compile; fail if any macro boundary disappeared.\n'
            + '\n'.join(f'set frame_macro [get_cells -quiet {{{name}}}]\n'
                         'if {[sizeof_collection $frame_macro] != 1} { error "missing hard macro instance" }\n'
                         'set_dont_touch $frame_macro true' for name in preserved) + '\n')
        (staging / 'README.md').write_text(
            '# ICS55 v2 FrameTop logical handoff\n\n'
            'Top: FrameTop; clock/reset/user_io[72:0]. Read synthesis.f using -F semantics.\n'
            'Link the ICS55 v2 GPIO and 9T libraries and macro timing models in the team backend.\n'
            'Do not synthesize models/*.sv or models/*.v. Hard macros use preserved blackboxes.\n'
            'Source constraints/preserve_macros.tcl after link, before compile.\n'
            'constraints/FrameTop.sdc is a configurable timing template, not timing signoff.\n'
            'simulation.f contains actual logical macro views and functional cell models.\n'
            'Use a four-state simulator supporting UDP and MOS switch primitives (e.g. Icarus/VCS).\n'
            'elaboration.f contains cell blackboxes for structural lint only, not simulation.\n'
            'The reference slot uses real RTL and external flash/PSRAM pins, without device models.\n'
            'Physical data, power connectivity, pads for supplies, and placement belong to the backend.\n'
            'The 9T HVT, LVT and SVT functional view omits specify blocks and drives timing-check\n'
            'nets from their input pins. See models/original/ and models/LICENSE for the sources.\n')
        write_json(staging / 'tapeout.lock.json', {
            'format': 1, 'technology': 'cx55', 'top': 'FrameTop', 'reference': config['reference'],
            'libraries': {name: sha for name, (sha, _) in used.items()}, 'slots': lock_slots,
            'files': {p.relative_to(staging).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in sorted(staging.rglob('*')) if p.is_file()},
        })
        staging.rename(output)
    print(f'ICS55 v2 logical handoff: {output}')
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--assembly', type=Path)
    parser.add_argument('--libraries', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        export(root, args.assembly or root / 'integration/assembly.json',
               args.output or root / 'dist/tapeout',
               libraries(root, args.libraries or root / 'integration/libraries.json'))
    except (MacroError, OSError, tarfile.TarError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

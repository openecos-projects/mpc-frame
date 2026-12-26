#!/usr/bin/env python3
"""Export a relocatable CX55 FrameTop logical handoff to the team backend."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile

import pll
import management
import bootrom
from frame_io import IO_PAD_BY_BIT
from integrate import assembly, integrate, libraries, reference_hz
from mpc_macro.macro_contract import INTERFACE, MacroError, read_json, write_json
from mpc_macro.svtools import DECLARATIONS, declarations, parse_group, parse_text, syntax
from ics55 import IO_MODEL, STANDARD_LIBRARY, STANDARD_MODELS, io_definitions, model_text


def checked_technology(root: Path, available: dict) -> dict[str, bytes]:
    tech = root / 'integration/technology/cx55'
    provenance = read_json(tech / 'provenance.json')
    if (provenance.get('version') != 'ics55-v2'
            or not isinstance(provenance.get('files'), dict)
            or set(provenance['files']) != {*STANDARD_MODELS, IO_MODEL}):
        raise MacroError('CX55 provenance must identify the IO model and all three 9T libraries')
    models = {}
    for name in (*STANDARD_MODELS, IO_MODEL):
        record = provenance['files'][name]
        data = (tech / name).read_bytes()
        if (not isinstance(record, dict) or hashlib.sha256(data).hexdigest() != record.get('sha256')):
            raise MacroError(f'original model hash/version mismatch: {name}')
        models[name] = data
    # The dependency label alone cannot prove which models were configured.
    text = model_text(tech, {'name': STANDARD_LIBRARY, 'sources': list(STANDARD_MODELS),
                             'functional': True})
    if available.get(STANDARD_LIBRARY) != (hashlib.sha256(text.encode()).hexdigest(), text):
        raise MacroError('configured CX55 library differs from the recorded ICsprout55 functional models')
    return models


def export(root: Path, manifest: Path, output: Path, available: dict, *, reference_pll=False,
           verilator=None) -> Path:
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
    firmware_hz = reference_hz(config, reference_pll)
    timing = pll.timing_profile()
    used = dict(assembly_libraries)
    standard = STANDARD_LIBRARY
    if standard not in available:
        raise MacroError(f'CX55 export requires library {standard}')
    originals = checked_technology(root, available)
    used[standard] = available[standard]
    # Detect collisions with the frame's process library before writing a handoff.
    declared = set()
    for _, text in used.values():
        names = set(declarations(parse_text(text), allow_udp=True))
        if declared & names:
            raise MacroError(f'duplicate process/library definitions: {sorted(declared & names)}')
        declared |= names
    io_names = io_definitions(originals[IO_MODEL])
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
        # Validate this snapshot, including all supplied tests. A previous build's
        # lock cannot establish whether the selected inputs still pass.
        integrate(root, manifest, generated, available, verilator or os.getenv('VERILATOR', 'verilator'),
                  240, resolved=resolved, reference_pll=reference_pll)
        validation = read_json(generated / 'assembly.lock.json')['validation']

        def copy(source: Path, relative: str) -> str:
            target = staging / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            return relative

        copy(generated / 'FrameMacroInstances.svh', 'rtl/FrameMacroInstances.svh')
        common = ['+define+FRAME_CX55', '+incdir+rtl']
        common.append(copy(generated / 'FrameMgmtCpu.sv', 'rtl/FrameMgmtCpu.sv'))
        copy(management.ROOT / 'integration/reference/LICENSE', 'management/LICENSE')
        for filename in ('control.S', 'host.py'):
            copy(management.ROOT / 'integration/management' / filename, 'management/' + filename)
        for name in (*management.RTL, 'FrameClockGate', 'FrameDesignControl', 'DesignIoMux', 'FramePads'):
            common.append(copy(root / f'integration/rtl/{name}.sv', f'rtl/{name}.sv'))
        try:
            bundle = pll.verify(pll.source())
        except ValueError as error:
            raise MacroError(str(error)) from error
        for view in pll.FILES:
            copy(bundle / view, 'pll/' + view)
        copy(pll.MANIFEST, 'pll/pll.sha256')
        common.append(copy(root / 'integration/rtl/FramePllControl.sv', 'rtl/FramePllControl.sv'))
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
                         '--output', str(staging / relative), '--clock-hz',
                         str(firmware_hz)], capture_output=True, text=True)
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

        # Define the default delay unit for legacy RTL without a timescale.
        (staging / 'checks').mkdir()
        (staging / 'checks/timescale.svh').write_text('`timescale 1ns/1ps\n')
        sim, synth = ['checks/timescale.svh', *common], ['+define+SYNTHESIS', *common]
        sim.append(copy(generated / bootrom.MODEL, 'models/' + bootrom.MODEL))
        synth.append(copy(generated / bootrom.STUB, 'checks/' + bootrom.STUB))
        copy(bootrom.CODE, 'management/control.romcode')
        sim.append('pll/' + pll.MODEL)
        sim.append(copy(root / 'integration/rtl/FramePllSim.sv', 'rtl/FramePllSim.sv'))
        # ECC needs the explicit attribute on the vendor's empty module.
        stub = (staging / 'pll/verilog/PLL_TOP.blackbox.v').read_text()
        (staging / 'checks/PLL_TOP.sv').write_text('(* blackbox *) ' + stub)
        synth.append('checks/PLL_TOP.sv')
        if config['reference']:
            # Icarus mis-elaborates the genvar in the PLIC port expressions.
            # Keep the upstream RTL intact for synthesis. Name the per-instance
            # constant explicitly in the simulation view.
            source = 'reference/ip/plic/rtl/plic_core.sv'
            loop = 'for (genvar i = 0; i < `PLIC_IRQ_NUM; i++) begin : PLIC_GATEPWAY_BLOCK'
            text = (staging / source).read_text()
            if text.count(loop) != 1:
                raise MacroError('review simulation adapter for changed PLIC gateway loop')
            view = 'checks/plic_core.sv'
            (staging / view).write_text(text.replace(loop,
                'for (genvar gateway = 0; gateway < `PLIC_IRQ_NUM; gateway++) begin : PLIC_GATEPWAY_BLOCK\n'
                '    localparam integer i = gateway;'))
            sim[sim.index(source)] = view

            # Icarus 12 rejects mixed procedural and continuous drivers even
            # on disjoint RCU vector bits. Isolate the sole procedural bit.
            source = 'reference/ip/rcu/rtl/apb4_rcu.sv'
            text = (staging / source).read_text()
            test_pin = 'rcu_clk_o[`RCU_TEST_CLK]'
            marker = '  // test clock out\n'
            if text.count(test_pin) != 6 or text.count(marker) != 1:
                raise MacroError('review simulation adapter for changed RCU test clock')
            # Before the reset flop settles the divider select is X for
            # a delta cycle. Retain the RTL's default divider then. Once
            # reset releases, unknown codes must still trigger the diagnostic.
            decode = 'unique case (s_bit_cdiv)'
            if text.count(decode) != 1 or text.count("s_core_div_val = 8'd3;") != 2:
                raise MacroError('review simulation adapter for changed RCU divider')
            text = text.replace(decode, "if (apb4_presetn === 1'b1 || !$isunknown(s_bit_cdiv)) " + decode)
            view = 'checks/apb4_rcu.sv'
            (staging / view).write_text(text.replace(test_pin, 'frame_test_clk').replace(
                marker, marker + '  logic frame_test_clk;\n'
                f'  assign {test_pin} = frame_test_clk;\n'))
            sim[sim.index(source)] = view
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
                expected = entry['metadata']['files'][entry['metadata']['views']['netlist']]
                if hashlib.sha256((staging / path).read_bytes()).hexdigest() != expected:
                    raise MacroError(f'netlist changed during handoff: {uid}')
                synth.append(copy(generated / f'blackbox-{uid}.sv', f'macros/{uid}/blackbox.sv'))

        # Real reference sources and process libraries join only at this handoff.
        # Check all definitions, including unused ones, before publishing it.
        group = {'sources': [line for line in common if not line.startswith('+')],
                 'include_dirs': [line.removeprefix('+incdir+') for line in common if line.startswith('+incdir+')],
                 'defines': {line.removeprefix('+define+'): None for line in common if line.startswith('+define+')}}
        # Reference contains legacy defparam; collect definitions without the
        # public macro language restrictions.
        frame_names = {bootrom.CELL, 'FrameTop', 'PLL_TOP', 'FramePllSim'}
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
        copy(tech / 'models/LICENSE', 'models/LICENSE')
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
        sdc = staging / 'constraints/FrameTop.sdc'
        sdc.write_text('set FRAME_CLOCK_PERIOD_NS 20.0\n' + sdc.read_text()
                       + f"\nset FRAME_PLL_PERIOD_NS {1e9 / timing['hz']:.9f}\n"
                       + (tech / 'ReferencePll.sdc').read_text())
        copy(tech / 'provenance.json', 'provenance.json')
        # Retain original model bytes for provenance; only functional models
        # are compiled by this framework.
        (staging / 'models/original').mkdir()
        for name in STANDARD_MODELS:
            (staging / 'models/original' / Path(name).name).write_bytes(originals[name])
        # Backend tools may use this after read/link to preserve direct macro instances.
        preserved = [f'u_macro_{e["slot"]}' for e in entries if e['view'] == 'netlist']
        preserved.extend(['u_pll', management.CONTRACT['rom']['instance']])
        (staging / 'constraints/preserve_macros.tcl').write_text(
            '# Source after read/link, before compile; fail if any macro boundary disappeared.\n'
            + '\n'.join(f'set frame_macro [get_cells -quiet {{{name}}}]\n'
                         'if {[sizeof_collection $frame_macro] != 1} { error "missing hard macro instance" }\n'
                         'set_dont_touch $frame_macro true' for name in preserved) + '\n')
        notes = [
            'Board input clock is 50 MHz (20 ns).',
            'See tapeout.lock.json for assembly lint and macro boundary test coverage by artifact digest.',
            'Review third-party redistribution permissions before sharing this directory.',
        ]
        untested = [str(e['slot']) for e in entries
                    if validation['artifacts'][e['artifact']]['status'] == 'structural_only']
        if untested:
            notes.append('STRUCTURAL CHECK ONLY (no functional tests) for slots ' + ', '.join(untested) + '.')
        if config['reference']:
            notes.extend([
                f"Slot 0 firmware expects {firmware_hz // 1000000} MHz. Match the selected clock configuration.",
                'Reference simulation uses PLIC and RCU compatibility views under checks/.',
                'Supply external flash and PSRAM models for reference simulation.',
            ])
        else:
            notes.append('Reference slot 0 is disabled.')
        notes.extend([
            'Keep 50 MHz running. Hold reset high for >=20 clocks. Use dedicated slot_sel[4:0],',
            'pll_en and pll_cfg[2:0]. Hold stable for the final two edges.',
            'mgmt_en=0 masks the manager. Hold the pin profile stable before masking and for 30 clocks.',
            'mgmt_en=1 allows a valid UART APPLY or STOP to override pins. RX/TX idle high, 115200 8N1.',
            'Use python3 management/host.py --help for the host protocol. All user pads are dedicated to slots.',
            f'{INTERFACE} IO bits 0..65 map to pads 7..72. Bits 66..72 map to pads 0..6.',
            'Bits 73..108 map to the same pad numbers. Slot 0 leaves them high impedance.',
            'For slot 0, GPIO 0..53 use pads 19..72 and GPIO 54..60 use pads 0..6.',
            'pll_en=0 selects 50 MHz direct and ignores pll_cfg. With pll_en=1, cfg=0 selects 25 MHz BP.',
            'Codes 1..7 select 100, 150, 200, 250, 300, 350 and 400 MHz respectively.',
            'UART profiles retain the full 13-bit EN/BP/N/SELECT/OD field in bits 19:7.',
            'Use the MHz value with management/host.py start. See rtl/FramePllDecode.sv for all tuples.',
            'PLL supplies AVDD, AVSS, DVDD, DVSS, DVDD_DRV and DVSS_DRV are open for system integration.',
            f"Link one {bootrom.CELL} at u_manager/u_rom. Read management/control.romcode in address order.",
            "Use the compiler views matching management.rom.code_sha256 in tapeout.lock.json.",
            "The portable ROM model embeds this image. Compiler views are private backend inputs.",
            'Only rtl/FramePllSim.sv supplies the model in pll/verilog/PLL_TOP.behavioral.v.',
            f"PLL output timing target {timing['hz']} Hz. Verify each intended operating mode separately.",
        ])
        notes.append('Abstract PLL only. No PLL GDS. Keep downloaded views out of public releases.')
        (staging / 'README.md').write_text(
            '# CX55 FrameTop logical handoff\n\n'
            'FrameTop has 123 signal pads including mgmt_en, mgmt_rx and mgmt_tx. Read synthesis.f using -F semantics.\n'
            'Link the real ICsprout55 CDG/9T libraries and macro timing models in the team backend.\n'
            'Do not synthesize models/*.sv or models/*.v. Hard macros use preserved blackboxes.\n'
            'Source constraints/preserve_macros.tcl after link, before compile.\n'
            'constraints/FrameTop.sdc is a configurable timing template, not timing signoff.\n'
            'simulation.f contains actual logical macro views and functional cell models.\n'
            'Use a four-state simulator supporting UDP and MOS switch primitives.\n'
            'For Icarus use -g2012 -gno-assertions. Check assertions separately.\n'
            'elaboration.f contains cell blackboxes for structural lint only, not simulation.\n'
            'Physical data, power connectivity, pads for supplies, and placement belong to the backend.\n'
            'Standard cells: ICsprout55 9THVT/9TLVT/9TSVT. simulation.f uses a functional view\n'
            'with zero-delay timing inputs; originals in models/original/ are retained for provenance only.\n'
            + '\n'.join(notes) + '\n')
        write_json(staging / 'tapeout.lock.json', {
            'validation': validation,
            'format': 1, 'technology': 'cx55', 'top': 'FrameTop', 'reference': config['reference'],
            'interface': INTERFACE, 'management': management.CONTRACT,
            'io_pad_by_bit': IO_PAD_BY_BIT,
            'reference_hz': firmware_hz,
            'pll': {'commit': pll.COMMIT, 'board_hz': 50000000, 'reference_hz': 25000000,
                    'instance': 'u_pll', 'timing': timing, 'supplies': 'unconnected',
                    'simulation_model': 'pll/' + pll.MODEL, 'multiply_mhz': list(range(100, 401, 50))},
            'libraries': {name: sha for name, (sha, _) in used.items()}, 'slots': lock_slots,
            'files': {p.relative_to(staging).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                      for p in sorted(staging.rglob('*')) if p.is_file()},
        })
        staging.rename(output)
    print(f'CX55 logical handoff: {output}')
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument('--assembly', type=Path)
    parser.add_argument('--libraries', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--reference-pll', action='store_true')
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        export(root, args.assembly or root / 'integration/assembly.json',
               args.output or root / 'dist/tapeout',
               libraries(root, args.libraries or root / 'integration/libraries.json'), reference_pll=args.reference_pll)
    except (MacroError, OSError, ValueError, tarfile.TarError) as exc:
        print(f'error: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

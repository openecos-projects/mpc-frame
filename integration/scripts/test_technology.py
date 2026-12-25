#!/usr/bin/env python3
"""Exercise real CX55 models, netlist integration, and a relocated logical handoff."""
from pathlib import Path
import argparse
import os
import shutil
import sys

from export_tapeout import export
from ics55 import STANDARD_LIBRARY, STANDARD_MODELS
from integrate import integrate, libraries
from mpc_macro.simulation import run
from mpc_macro.macro_contract import MacroError, cell_name, read_json, write_json

ROOT = Path(__file__).resolve().parents[2]


def user_export(work, private, uid, available, verilator):
    """Exercise the standalone User Kit and the importer with separate model copies."""
    user = work / 'user'
    shutil.copytree(ROOT / 'integration/tests/technology/macro', user)
    shutil.copy2(private / 'macro.v', user / 'macro.v')
    (user / 'models').mkdir()
    for source in STANDARD_MODELS:
        shutil.copy2(private / 'integration/technology/cx55' / source, user / source)
    write_json(user / 'macro.json', {
        'uid': uid, 'rtl': {'sources': ['MacroTop.sv']}, 'netlist': {'sources': ['macro.v']},
        'tests': [{'name': 'cells', 'top': 'MacroTb', 'sources': ['MacroTb.sv']}],
        'dependencies': [{'name': STANDARD_LIBRARY, 'sources': list(STANDARD_MODELS), 'functional': True}],
    })
    for command in ('export', 'netlist-check'):
        run([sys.executable, '-m', 'mpc_macro.macro', '--root', str(user),
             '--verilator', verilator, command], user, work / f'user-{command}.log', 240)
    prepared = read_json(user / 'build/prepared/prepared.json')
    assert prepared['dependencies'][0]['sha256'] == available[STANDARD_LIBRARY][0]
    archive, = (user / 'dist').glob('*.tar')
    shutil.copy2(archive, private / 'macro.tar')


def check_validation(private, manifest, available, verilator, generated, package):
    lock = generated / 'assembly.lock.json'
    before = lock.read_bytes()
    validation = read_json(lock)['validation']
    assert validation == read_json(package / 'tapeout.lock.json')['validation']
    assert validation['lint'] == 'passed'
    identifier, = validation['artifacts']
    assert identifier == read_json(lock)['slots'][0]['artifact']
    assert validation['artifacts'][identifier] == {
        'status': 'passed', 'views_tested': ['netlist', 'rtl'], 'tests': ['cells']}

    # Replace just the netlist after a successful integration. It still elaborates
    # but the DFF can no longer capture a high input. Both entry points must fail.
    netlist = private / 'macro.v'
    good = netlist.read_text()
    netlist.write_text(good.replace('.D(io_in[8])', ".D(1'b0)"))
    rejected = private / 'dist/rejected'
    for attempt in (lambda: integrate(private, manifest, generated, available, verilator, 240),
                    lambda: export(private, manifest, rejected, available, verilator=verilator)):
        try:
            attempt()
        except MacroError as exc:
            if 'netlist-cells/run.log' not in str(exc):
                raise
        else:
            raise AssertionError('functionally incorrect netlist was accepted')
        assert not rejected.exists() and lock.read_bytes() == before
    netlist.write_text(good)

    plan = read_json(manifest)
    for entry in plan['macros']:
        del entry['rtl_export']
    standalone = private / 'signal-only.json'
    write_json(standalone, plan)
    output = export(private, standalone, private / 'build/signal-only', available, verilator=verilator)
    result, = read_json(output / 'tapeout.lock.json')['validation']['artifacts'].values()
    assert result == {'status': 'structural_only', 'views_tested': [], 'tests': []}
    assert 'STRUCTURAL CHECK ONLY' in (output / 'README.md').read_text()


def check_management(handoff, log, compiler, vvp):
    """Run the exported UART host through real CDG pads on the reference-only assembly."""
    tests = ROOT / 'integration/tests/management'
    lock = read_json(handoff / 'tapeout.lock.json')
    assert lock['reference'] and not lock['slots']
    binary = log / 'host.vvp'
    run([*compiler, '-g2012', '-gno-assertions', '-s', 'HostTb',
         '-I', str(tests), '-o', str(binary), '-f', 'simulation.f', str(tests / 'HostTb.sv')],
        handoff, log / 'host-compile.log', 180)
    run([sys.executable, str(tests / 'test_host.py'), str(handoff / 'management'),
         vvp, str(binary)],
        handoff, log / 'host.log', 240)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verilator', default='verilator')
    args = parser.parse_args()
    work = ROOT / 'build/technology-test'
    shutil.rmtree(work, ignore_errors=True)
    private = work / 'private'
    private.mkdir(parents=True)
    for path in ('integration/rtl', 'integration/technology', 'integration/reference/hw',
                 'integration/reference/scripts', 'integration/reference/config'):
        shutil.copytree(ROOT / path, private / path)
    shutil.copy2(ROOT / 'integration/libraries.json', private / 'libraries.json')
    available = libraries(private, private / 'libraries.json')
    uid = 'c' * 32
    cell = cell_name({'uid': uid, 'top': 'MacroTop'})
    (private / 'macro.v').write_text(f'''module {cell}(
input wire clock, reset, input wire [72:0] io_in, output wire [72:0] io_out, io_oe);
DFFRNQX1_9TSVT u_ff (.D(io_in[8]), .RN(~reset), .CK(clock), .Q(io_out[0]));
INVX1_9TLVT u_inv (.A(io_in[9]), .Y(io_out[1]));
INVX1_9THVT u_inv_h (.A(io_in[9]), .Y(io_out[2]));
assign io_out[72] = io_out[0];
assign io_out[71:3] = 0;
assign io_oe = reset ? 73'b0 : {{1'b1, 72'h7}};
endmodule
''')
    user_export(work, private, uid, available, args.verilator)
    entry = {'uid': uid, 'cell': cell, 'netlist': 'macro.v', 'rtl_export': 'macro.tar'}
    manifest = private / 'assembly.json'
    write_json(manifest, {'reference': False,
               'macros': [{'slot': slot, **entry} for slot in (1, 127)]})
    generated = private / 'build/assembly'
    integrate(private, manifest, generated, available, args.verilator, 240)
    package = export(private, manifest, private / 'build/handoff', available, verilator=args.verilator)
    check_validation(private, manifest, available, args.verilator, generated, package)
    sdc = (package / 'constraints/FrameTop.sdc').read_text()
    assert 'FRAME_CLOCK_PERIOD_NS 20.0' in sdc
    assert 'set frame_inputs [get_ports {user_io[*] slot_sel[*] pll_en pll_bp pll_n[*] pll_select pll_od[*] mgmt_en mgmt_rx}]' in sdc
    assert 'set frame_outputs [get_ports {user_io[*] mgmt_tx}]' in sdc
    for header in (generated / f'blackbox-{uid}.sv', package / 'macros' / uid / 'blackbox.sv'):
        assert header.read_text().count('[72:0]') == 2
    notes = (package / 'README.md').read_text()
    assert 'slot 0 is disabled' in notes and 'PLIC' not in notes
    relocated = work / 'relocated'
    shutil.copytree(package, relocated)
    reference_manifest = private / 'reference.json'
    write_json(reference_manifest, {'reference': True, 'macros': []})
    # Export must regenerate the package from configuration without a prior simulation.
    stale = private / 'integration/reference/build/generated/soc_pkg.sv'
    stale.parent.mkdir(parents=True)
    stale.write_text('stale package')
    reference_package = export(private, reference_manifest, private / 'dist/reference-handoff', available,
                               verilator=args.verilator)
    generated_package = reference_package / 'reference/generated/soc_pkg.sv'
    assert "SOC_RESET_PC = 32'h3000_0000" in generated_package.read_text()
    assert stale.read_text() == 'stale package'
    assert 'reference/ip/plic/rtl/plic_core.sv' in (reference_package / 'synthesis.f').read_text()
    assert not (private / 'integration/reference/hw/include/soc_pkg.sv').exists()
    reference_relocated = work / 'reference-relocated'
    shutil.copytree(reference_package, reference_relocated)
    # No input source path should be needed after export.
    shutil.rmtree(private / 'integration')
    tb = ROOT / 'integration/tests/technology/FrameTechnologyTb.sv'
    iverilog = os.environ.get('IVERILOG') or shutil.which('iverilog')
    if iverilog:
        iverilog = shutil.which(iverilog) or str(Path(iverilog).resolve())
    local = ROOT / '.tools/iverilog/usr'
    compiler = [iverilog] if iverilog else [str(local / 'bin/iverilog'), '-B', str(local / 'lib/x86_64-linux-gnu/ivl')]
    vvp = os.environ.get('VVP') or shutil.which('vvp') or str(local / 'bin/vvp')
    if not Path(compiler[0]).is_file():
        raise SystemExit('Icarus Verilog is required for real UDP/MOS cell models; install iverilog or set IVERILOG/VVP.')
    mux_tb = ROOT / 'integration/tests/control/DesignIoMuxTb.sv'
    run([*compiler, '-g2012', '-s', 'DesignIoMuxTb', '-o', str(work / 'mux.vvp'),
         'rtl/DesignIoMux.sv', str(mux_tb)], relocated, work / 'mux-compile.log', 60)
    run([vvp, str(work / 'mux.vvp')], relocated, work / 'mux-run.log', 60)
    run([*compiler, '-g2012', '-s', 'FrameTechnologyTb', '-o', str(work / 'sim.vvp'),
         '-f', 'simulation.f', str(tb)], relocated, work / 'compile.log', 180)
    run([vvp, str(work / 'sim.vvp')], relocated, work / 'run.log', 60)
    run([*compiler, '-g2012', '-gno-assertions', '-s', 'ReferenceDecodeTb',
         '-o', str(work / 'decode.vvp'), '-f', 'simulation.f', str(tb.with_name('ReferenceDecodeTb.sv'))],
        reference_relocated, work / 'decode-compile.log', 180)
    run([vvp, str(work / 'decode.vvp')], reference_relocated, work / 'decode-run.log', 60)
    reference_tb = tb.with_name('ReferencePadsTb.sv')
    run([*compiler, '-g2012', '-gno-assertions', '-s', 'ReferencePadsTb',
         '-o', str(work / 'reference.vvp'), '-f', 'simulation.f', str(reference_tb)],
        reference_relocated, work / 'reference-compile.log', 180)
    run([vvp, str(work / 'reference.vvp')], reference_relocated, work / 'reference-run.log', 60)
    check_management(reference_relocated, work, compiler, vvp)
    # Structural checks use exact cell port declarations, never substitute logic.
    run([args.verilator, '--lint-only', '--timing', '--timescale', '1ns/1ps',
         '--top-module', 'FrameTop', '-F', 'elaboration.f'],
        relocated, work / 'elaboration.log', 180)
    run([args.verilator, '--lint-only', '--timing', '--timescale', '1ns/1ps',
         '--top-module', 'FrameTop', '-F', 'elaboration.f'],
        reference_relocated, work / 'reference-elaboration.log', 180)
    print('CX55 TECHNOLOGY AND RELOCATED EXPORT PASS')


if __name__ == '__main__':
    main()

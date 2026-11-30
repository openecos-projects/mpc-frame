#!/usr/bin/env python3
"""Acceptance: standalone export, two colliding designs, RTL/gates, direct assembly."""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'integration/tests/macros'), str(ROOT / 'user-kit/scripts'), str(ROOT / 'scripts')]
from fixtures import fixture, gate_netlist
from macro import prepare, export_rtl, run, verilator_flags
from macro_contract import MacroError, read_json, write_json
from export_user_kit import export_user_kit
from clean_workspace import clean_workspace
from integrate import generate, libraries


def frame_test(work: Path, generated: Path, verilator: str, *, full: bool) -> None:
    tb = work / 'AssemblyTb.sv'
    selection = '''for (int slot = 1; slot < 128; slot++) begin
      select_slot(7'(slot));
      if (pins[14:7] !== (8'h3c ^ ((slot % 2 != 0) ? 8'd23 : 8'd71))) $fatal(1, "full slot %0d", slot);
    end''' if full else '''select_slot(7'd1);
    if (pins[14:7] !== (8'h3c ^ 8'd23)) $fatal(1, "macro 1");
    select_slot(7'd127);
    if (pins[14:7] !== (8'h3c ^ 8'd71)) $fatal(1, "macro 127");
    select_slot(7'd64);
    if (dut.payload_oe !== 0 || dut.selection_valid !== 0) $fatal(1, "empty slot");'''
    tb.write_text('''module AssemblyTb;
  timeunit 1ns; timeprecision 1ps;
  logic clock;
  logic reset=1;
  tri [72:0] pins;
  logic [6:0] selected=0;
  assign pins[6:0] = selected;
  assign pins[22:15] = 8'h3c;
  FrameTop dut(.clock(clock), .reset(reset), .user_io(pins));
  initial clock=0;
  always #5 clock=~clock;
  task automatic select_slot(input logic [6:0] value);
    @(negedge clock); reset=1; selected=value;
    repeat(20) @(negedge clock);
    if (dut.payload_oe !== 0) $fatal(1, "reset isolation");
    reset=0;
    repeat(6) @(negedge clock);
  endtask
  initial begin
    ''' + selection + '''
    $display("DIRECT ASSEMBLY PASS"); $finish;
  end
endmodule
''')
    build = generated / 'obj'
    run([verilator, '--binary', *verilator_flags(), '--top-module', 'AssemblyTb',
         '--Mdir', str(build), '-F', str(generated / 'simulation.f'), str(tb)],
        work, generated / 'compile.log', 240)
    run([str(build / 'VAssemblyTb')], work, generated / 'run.log', 60)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verilator', default='verilator')
    args = parser.parse_args()
    work = ROOT / 'build/macro-e2e'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    exported = work / 'exported-kit'
    export_user_kit(ROOT, exported)
    command = [sys.executable, str(exported / 'scripts/macro.py'), '--root', str(exported), '--verilator', args.verilator]
    run(['make', 'init', f'PYTHON={sys.executable}'], exported, work / 'init.log', 30)
    run(command + ['trace'], exported, work / 'public-trace.log', 240)
    assert (exported / 'build/waves/rtl-smoke.fst').stat().st_size > 0
    run(command + ['export'], exported, work / 'public-export.log', 240)
    private = work / 'private'
    private.mkdir()
    (private / 'integration').mkdir()
    shutil.copytree(ROOT / 'integration/rtl', private / 'integration/rtl')
    shutil.copytree(ROOT / 'integration/mk', private / 'integration/mk')
    shutil.copy2(ROOT / 'Makefile', private / 'Makefile')
    incoming = []
    available = None
    for uid, value in [('a' * 32, 23), ('b' * 32, 71)]:
        user = work / f'user-{value}'
        fixture(user, uid, value, top=f"ExampleMacro{value}")
        if value == 23:
            source = user / 'rtl/design.sv'
            source.write_text('// 用户设计\n' + source.read_text()
                              .replace('module fifo(', 'module \\fifo.impl (')
                              .replace('endmodule : fifo', 'endmodule : \\fifo.impl ')
                              .replace('fifo inner_fifo(', '\\fifo.impl inner_fifo(')
                              .replace('module uart(input', '''interface byte_bus; logic [7:0] data; endinterface
module bus_copy(byte_bus x, output wire [7:0] y); assign y=x.data; endmodule
module uart(input''')
                              .replace('\\fifo.impl inner_fifo(.a(a), .y(y));', '''byte_bus link();
  \\fifo.impl inner_fifo(.a(a), .y(link.data));
  bus_copy copy_value(link, y);'''))
        state, prepared = prepare(user)
        path = export_rtl(user, state, prepared)
        # The team backend runs after RTL export; netlists are separate inputs.
        gate_netlist(user, uid, value)
        model = user / 'models/cells.v'
        model.write_text(model.read_text().replace('endmodule',
                         'initial $display("cell model %s", `__FILE__); endmodule'))
        if available is None:
            shutil.copytree(user / 'models', private / 'models')
            write_json(private / 'integration/libraries.json', {'default_dependencies': ['test-cells'], 'libraries': [
                {'name': 'test-cells', 'sources': ['models/cells.v']}]})
            available = libraries(private, private / 'integration/libraries.json')
        incoming.append({'slot': 1 if value == 23 else 127, 'uid': uid,
                         'cell': state['cell'],
                         'rtl_export': path.relative_to(work).as_posix(),
                         'netlist': f'user-{value}/backend/design.v'})
        run([sys.executable, str(exported / 'scripts/macro.py'), '--root', str(user),
             '--verilator', args.verilator, 'netlist-check'], user,
            work / f'user-{value}-netlist-check.log', 240)
    manifest = work / 'assembly.json'
    minimal = [{key: value for key, value in entry.items() if key not in {'uid', 'cell'}}
               for entry in incoming]
    write_json(manifest, {'reference': False, 'macros': minimal})
    plan_bytes = manifest.read_bytes()
    make_args = [f'PYTHON={sys.executable}', f'VERILATOR={args.verilator}',
                 f'INTEGRATION_TOOL={ROOT / "integration/scripts/integrate.py"}',
                 f'ASSEMBLY={manifest}']
    run(['make', 'integrate', *make_args], private, work / 'integration.log', 300)
    assert manifest.read_bytes() == plan_bytes
    identifiers = [entry['artifact'] for entry in read_json(private / 'build/assembly/assembly.lock.json')['slots']]
    log = work / 'expected-contention.log'
    binary = private / 'build/macro-tests' / identifiers[0] / 'build/tests/rtl-smoke/obj/VMacroTb'
    try:
        run([str(binary), '+force-contention'], private, log, 60)
    except MacroError:
        if 'macro IO contention' not in log.read_text():
            raise
    else:
        raise AssertionError('contention monitor did not reject simultaneous drive')
    for view in ('rtl', 'netlist', 'mixed'):
        write_json(manifest, {'reference': False, 'macros': [
            {**entry, 'view': ('rtl' if index == 0 else 'netlist') if view == 'mixed' else view}
            for index, entry in enumerate(minimal)]})
        output = private / f'build/{view}'
        run(['make', 'lint', *make_args, f'ASSEMBLY_OUTPUT={output}'],
            private, work / f'{view}-make-lint.log', 120)
        frame_test(private, output, args.verilator, full=False)
    # Netlists alone remain supported with explicit frozen identities.
    netlists = [{key: value for key, value in entry.items() if key != 'rtl_export'} for entry in incoming]
    write_json(manifest, {'reference': False, 'macros': netlists})
    output = private / 'build/netlist-only'
    run(['make', 'integrate', *make_args, f'ASSEMBLY_OUTPUT={output}'],
        private, work / 'netlist-only-integration.log', 180)
    assert '2 structural checks only' in (work / 'netlist-only-integration.log').read_text()
    frame_test(private, output, args.verilator, full=False)
    write_json(manifest, {'reference': False, 'macros': [
        {**netlists[(slot + 1) % 2], 'slot': slot} for slot in range(1, 128)]})
    output = private / 'build/full'
    generate(private, manifest, output, available)
    frame_test(private, output, args.verilator, full=True)
    original_lock = read_json(output / 'assembly.lock.json')
    clean_workspace(private)
    assert not (private / 'build').exists()
    generate(private, manifest, output, available)
    assert read_json(output / 'assembly.lock.json') == original_lock
    print('MACRO END-TO-END PASS: public RTL export, one-plan integration, private RTL isolation, unchanged netlist names, sparse/127 slots, clean rebuild')


if __name__ == '__main__':
    main()

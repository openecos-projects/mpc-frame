"""Pass public user exports through the frame and exercise the shared PLL on real pads."""
import argparse
import os
from pathlib import Path
import sys
import tempfile

from export_tapeout import export
from integrate import libraries
from mpc_macro.macro_contract import read_json, write_json
from mpc_macro.simulation import run
import pll


def user_export(directory, log, top, source, uid, verilator):
    user = directory / top
    user.mkdir()
    write_json(user / 'macro.json', {
        'uid': uid, 'top': top, 'clock': {'source': source}, 'rtl': {'sources': ['pulse.sv']},
        'tests': [{'name': 'pulse', 'top': 'PulseTb', 'sources': ['tb.sv']}],
    })
    (user / 'pulse.sv').write_text(f"""module {top} (
    input wire clock, reset, input wire [65:0] io_in, output wire [65:0] io_out, io_oe);
  logic pulse;
  always_ff @(posedge clock or posedge reset)
    if (reset) pulse <= 0;
    else pulse <= ~pulse;
  assign io_out = {{64'b0, io_in[2], pulse}};
  assign io_oe = reset ? '0 : 66'b11;
endmodule
""")
    (user / 'tb.sv').write_text(f"""module PulseTb;
  timeunit 1ns; timeprecision 1ps;
  logic clock, reset = 1;
  logic [65:0] test_io_oe = 66'd4, io_in = 66'd4;
  wire [65:0] io_out, io_oe;
  {top} dut(.*);
  initial clock = 0;
  always #(500 / `MPC_CLOCK_MHZ) clock = ~clock;
  initial begin
    @(negedge clock);
    if ($time != {10 if source == 'pll' else 20} || io_oe !== 0) $fatal(1, "clock/reset");
    reset = 0;
    @(negedge clock);
    if (io_out !== 3 || io_oe !== 3) $fatal(1, "pulse");
    $finish;
  end
endmodule
""")
    run([sys.executable, '-m', 'mpc_macro.macro', '--root', str(user), '--verilator', verilator,
         'export'], user, log / f'{top}.log', 180)
    archive, = (user / 'dist').glob('*.tar')
    return str(archive.relative_to(directory))


def simulate_pads(handoff, log, label, *, board=False, peer=False, reference=False, ref_pll=False):
    root = pll.ROOT
    params = dict(HAS_BOARD=board, HAS_PEER=peer, HAS_REFERENCE=reference, REF_PLL=ref_pll)
    binary = log / f'{label}.vvp'
    run([os.environ.get('IVERILOG', 'iverilog'), '-g2012', '-gno-assertions', '-s', 'UserPllTb',
         *(f'-PUserPllTb.{k}={int(v)}' for k, v in params.items()), '-o', str(binary),
         '-f', 'simulation.f', str(root / 'integration/tests/pll/UserPllTb.sv')],
        handoff, log / f'{label}-compile.log', 180)
    run([os.environ.get('VVP', 'vvp'), str(binary)], handoff, log / f'{label}.log', 90)
    output = (log / f'{label}.log').read_text()
    assert 'USER PLL PASS' in output
    assert 'WARNING: checks/apb4_rcu.sv' not in output, output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verilator', default='verilator')
    args = parser.parse_args()
    root = pll.ROOT
    log = root / 'build/user-pll'
    log.mkdir(parents=True, exist_ok=True)
    available = libraries(root, root / 'integration/libraries.json')
    with tempfile.TemporaryDirectory(dir=log) as tmp:
        directory = Path(tmp)
        fast = user_export(directory, log, 'UserPll', 'pll', 'c' * 32, args.verilator)
        direct = user_export(directory, log, 'UserBoard', 'board', 'd' * 32, args.verilator)
        recipes = [
            ('single', False, False, False, False),
            ('users', False, False, True, True),
            ('mixed', True, False, True, False),
            ('shared', True, True, True, False),
        ]
        for label, reference, ref_pll, board, peer in recipes:
            slots = [{'slot': 42, 'rtl_export': fast}]
            if board:
                slots.append({'slot': 7, 'rtl_export': direct})
            if peer:
                slots.append({'slot': 127, 'rtl_export': fast})
            plan = directory / 'assembly.json'
            write_json(plan, {'reference': reference, 'macros': slots})
            handoff = export(root, plan, directory / label, available, reference_pll=ref_pll)
            lock = read_json(handoff / 'tapeout.lock.json')
            assert lock['pll']['slots'] == ([0] if ref_pll else []) + [42] + ([127] if peer else [])
            assert lock['pll']['slot0_hz'] == ((100000000 if ref_pll else 50000000) if reference else None)
            assert all(e['clock']['frequency_mhz'] == (50 if e['slot'] == 7 else 100) for e in lock['slots'])
            if reference:
                expected = f"SOC_CLOCK_HZ = {lock['pll']['slot0_hz']};"
                assert expected in (handoff / 'reference/generated/soc_pkg.sv').read_text()
            assert (handoff / 'simulation.f').read_text().count('PLL_TOP.behavioral.v') == 1
            assert (handoff / 'synthesis.f').read_text().count('checks/PLL_TOP.sv') == 1
            simulate_pads(handoff, log, label, board=board, peer=peer, reference=reference, ref_pll=ref_pll)
    print('USER PLL PASS: standalone, repeated user, mixed and shared reference clocks')


if __name__ == '__main__':
    main()

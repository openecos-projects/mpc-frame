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


def user_export(directory, log, top, uid, verilator):
    user = directory / top
    user.mkdir()
    write_json(user / 'macro.json', {
        'uid': uid, 'top': top, 'rtl': {'sources': ['pulse.sv']},
        'tests': [{'name': 'pulse', 'top': 'PulseTb', 'sources': ['tb.sv']}],
    })
    (user / 'pulse.sv').write_text(f"""module {top} (
    input wire clock, reset, input wire [108:0] io_in, output wire [108:0] io_out, io_oe);
  logic pulse;
  always_ff @(posedge clock or posedge reset)
    if (reset) pulse <= 0;
    else pulse <= ~pulse;
  assign io_out = {{io_in[46:11], io_in[10:4], {{13{{pulse}}}}, 51'b0, io_in[2], pulse}};
  assign io_oe = reset ? '0 : {{56'hffffffffffffff, 51'b0, 2'b11}};
endmodule
""")
    (user / 'tb.sv').write_text(f"""module PulseTb;
  timeunit 1ns; timeprecision 1ps;
  bit test_passed;
  logic clock, reset = 1;
  logic [108:0] test_io_oe = 109'h7ffffffffff4, io_in = 109'h7ffffffffff4;
  wire [108:0] io_out, io_oe;
  {top} dut(.*);
  initial clock = 0;
  always #10 clock = ~clock;
  initial begin
    @(negedge clock);
    if ($time != 20 || io_oe !== 0) $fatal(1, "clock/reset");
    reset = 0;
    @(negedge clock);
    if (io_out !== {{56'hffffffffffffff, 51'b0, 2'b11}} || io_oe !== io_out) $fatal(1, "pulse");
    test_passed = 1;
    $finish;
  end
endmodule
""")
    run([sys.executable, '-m', 'mpc_macro.macro', '--root', str(user), '--verilator', verilator,
         'export'], user, log / f'{top}.log', 180)
    archive, = (user / 'dist').glob('*.tar')
    return str(archive.relative_to(directory))


def simulate_pads(handoff, log, label, *, slot7=False, slot31=False, reference=False, ref_pll=False, outputs=False):
    root = pll.ROOT
    ticks = int(os.environ.get('USER_PAD_UART_TICKS', '434'))
    if ticks not in (64, 434):
        raise ValueError('USER_PAD_UART_TICKS must be 64 (accelerated) or 434 (115200 baud)')
    params = dict(TICKS=ticks, HAS_SLOT7=slot7, HAS_SLOT31=slot31, HAS_REFERENCE=reference, REF_PLL=ref_pll,
                  DRIVE_HIGH_PINS=outputs)

    def run_case(name, options, timeout):
        binary = log / f'{name}.vvp'
        run([os.environ.get('IVERILOG', 'iverilog'), '-g2012', '-gno-assertions', '-s', 'UserPllTb',
             '-I', str(root / 'integration/tests/management'),
             *(f'-PUserPllTb.{k}={int(v)}' for k, v in options.items()), '-o', str(binary),
             '-f', 'simulation.f', str(root / 'integration/tests/pll/UserPllTb.sv')],
            handoff, log / f'{name}-compile.log', 180)
        result = log / f'{name}.log'
        run([os.environ.get('VVP', 'vvp'), str(binary)], handoff, result, timeout)
        output = result.read_text()
        assert 'BUS CONFLICT' not in output and 'WARNING: checks/apb4_rcu.sv' not in output, output
        return output

    # The single-slot bench also performs the full serial takeover. Keep
    # the HDL watchdog active even on slower hosts running at board baud.
    timeout = 600 if not slot7 and not reference and ticks == 434 else 240
    output = run_case(label, params, timeout)
    if not slot7 and not reference:
        assert 'STRAP DECODE PASS' in output and 'MULTIPLIER SWEEP PASS' in output
        assert f'USER UART PASS {ticks} clocks/bit' in output
    assert 'USER PLL PASS' in output
    if outputs and not slot7 and not reference:
        # Cover every legal N/SELECT/OD tuple through actual UART commands.
        # Accelerate only the serial link in this additional run.
        result = run_case('uart-sweep', dict(params, TICKS=16, UART_SWEEP=1), 300)
        assert 'UART MULTIPLIER SWEEP PASS 13 tuples' in result, result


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
        pulse = user_export(directory, log, 'UserPulse', 'c' * 32, args.verilator)
        other = user_export(directory, log, 'UserPeer', 'd' * 32, args.verilator)
        recipes = [
            ('single', False, False, False, False),
            ('users', False, False, True, True),
            ('mixed', True, False, True, False),
            ('shared', True, True, True, False),
        ]
        for label, reference, ref_pll, slot7, slot31 in recipes:
            slots = [{'slot': 1, 'rtl_export': pulse}]
            if slot7:
                slots.append({'slot': 7, 'rtl_export': other})
            if slot31:
                slots.append({'slot': 31, 'rtl_export': pulse})
            plan = directory / 'assembly.json'
            write_json(plan, {'reference': reference, 'macros': slots})
            handoff = export(root, plan, directory / label, available, reference_pll=ref_pll,
                             verilator=args.verilator)
            lock = read_json(handoff / 'tapeout.lock.json')
            assert lock['management']['config_pins'] == ['pll_en', 'pll_cfg[2:0]', 'slot_sel[4:0]']
            assert lock['reference_hz'] == ((100000000 if ref_pll else 50000000) if reference else None)
            assert all('clock' not in e for e in lock['slots'])
            if reference:
                expected = f"SOC_CLOCK_HZ = {lock['reference_hz']};"
                assert expected in (handoff / 'reference/generated/soc_pkg.sv').read_text()
            assert (handoff / 'simulation.f').read_text().count('PLL_TOP.behavioral.v') == 1
            assert (handoff / 'synthesis.f').read_text().count('checks/PLL_TOP.sv') == 1
            simulate_pads(handoff, log, label, slot7=slot7, slot31=slot31, reference=reference, ref_pll=ref_pll, outputs=True)
    print('USER PLL PASS: standalone, repeated user, mixed and shared reference clocks')


if __name__ == '__main__':
    main()

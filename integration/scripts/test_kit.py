"""Test the pinned User Kit template with the actual Frame CLI and chip pads."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile

from mpc_macro.macro import export_rtl, prepare
from mpc_macro.macro_contract import MacroError, read_json, write_json
from mpc_macro.simulation import run
from test_user_pll import simulate_pads
import pll


def expect_feedback(command, failure, bit, lock):
    """Require the pin diagnostic and preserve the last passing assembly."""
    previous = lock.read_bytes()
    try:
        run(command, pll.ROOT, failure, 180)
    except MacroError:
        detail = failure.read_text()
        if 'UNOPTFLAT' not in detail or f'MacroIoLint.io_in[{bit}]' not in detail:
            raise
        assert lock.read_bytes() == previous
    else:
        raise AssertionError(f'feedback on bit {bit} escaped lint, see {failure}')


def check_boundary_rejections(work, log, kit, make, output):
    """Replay faulty third-party benches without using the Kit CLI gate."""
    tb = kit / 'tests/MacroTb.sv'
    rtl = kit / 'rtl/MacroTop.sv'
    bench, design = tb.read_text(), rtl.read_text()
    plan = work / 'incomplete.json'
    lock = output / 'assembly.lock.json'
    previous = lock.read_bytes()
    handoff = work / 'invalid-handoff'
    # API packaging lets us simulate a package produced without running tests.
    for name, source, test, reason in [
        ('early', design, bench.replace('always #10 clock = ~clock;', 'initial #10 clock = 1;')
         .replace('  initial begin #1000; $fatal(1, "test timed out"); end', ''),
         'ended without $finish'),
        ('incomplete', design, bench.replace('    test_io_out[2] = 1;', '    $finish;'),
         'boundary test ended before test_passed'),
        ('reset', design.replace("109'b0 : 109'b11", "(109'b1 << 108) : 109'b11"),
         bench.replace('io_oe !== 0', 'io_oe[1:0] !== 0'), 'macro IO enabled during reset'),
    ]:
        rtl.write_text(source)
        tb.write_text(test)
        package = export_rtl(kit, *prepare(kit))
        write_json(plan, {'reference': False, 'macros': [
            {'slot': 31, 'rtl_export': package.relative_to(work).as_posix()}]})
        action = 'integrate' if name == 'early' else 'tapeout-export'
        failure = log / f'expected-{name}.log'
        try:
            run([*make, action, 'REFERENCE_PLL=0', f'ASSEMBLY={plan}',
                 f'ASSEMBLY_OUTPUT={output}', f'TAPEOUT_OUTPUT={handoff}'],
                pll.ROOT, failure, 240)
        except MacroError:
            if reason not in failure.read_text():
                raise
        else:
            raise AssertionError(f'{action} accepted invalid {name} test')
        assert not handoff.exists() and lock.read_bytes() == previous
    rtl.write_text(design)
    tb.write_text(bench)


def check_netlist_io(work, log, make, package, uid):
    """Check returned signal netlists against the public template's IO contract."""
    netlist = work / 'mapped.v'
    plan = work / 'netlist.json'
    output = work / 'mapped'
    handoff = work / 'mapped-handoff'
    options = [*make, f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={output}', 'REFERENCE_PLL=0']
    # Two instances and the reference reproduce a packed-bus warning on an
    # acyclic path from input 2 to output 1. Lint each distinct macro once.
    good = """module MacroTop(input wire clock, reset, input wire [108:0] io_in,
                output wire [108:0] io_out, io_oe);
  wire enable, next_bit, q0;
  INVX1_9TSVT en(.Y(enable), .A(reset));
  INVX1_9TSVT inv(.Y(next_bit), .A(q0));
  DFFRNQX1_9TSVT ff(.Q(q0), .D(next_bit), .CK(clock), .RN(enable));
  assign io_out = {107'b0, io_in[2], q0};
  assign io_oe = {107'b0, enable, enable};
endmodule
"""
    netlist.write_text(good)
    entries = [{'slot': slot, 'netlist': netlist.name, 'rtl_export': package} for slot in (13, 29)]
    write_json(plan, {'reference': True, 'macros': entries})
    success = log / 'netlist-packed.log'
    run([*options, 'integrate'], pll.ROOT, success, 360)
    assert success.read_text().count('--top-module MacroIoLint') == 1
    lock = output / 'assembly.lock.json'
    result, = read_json(lock)['validation']['artifacts'].values()
    assert result['views_tested'] == ['netlist', 'rtl']

    # Input 2 selects two byte values. Bit 2 is always undriven and no
    # output bit is read back, even if the tool groups the entire mux.
    netlist.write_text(good.replace("107'b0, io_in[2], q0", "101'b0, io_in[2] ? 8'hf0 : 8'h0b")
                           .replace("{107'b0, enable, enable}", "reset ? 109'b0 : 109'hfb"))
    bare = {'slot': 13, 'cell': 'MacroTop', 'uid': uid, 'netlist': netlist.name}
    write_json(plan, {'reference': False, 'macros': [bare]})
    run([*options, 'integrate'], pll.ROOT, log / 'netlist-mux.log', 360)

    # The template smoke test never asserts input 3. The mapped view must
    # still reject this conditional feedback, even without a test archive.
    netlist.write_text(good.replace('io_in[2]', 'io_in[3] ? ~io_in[1] : io_in[2]'))
    for kind, entry in [('paired', entries[0]), ('bare', bare)]:
        write_json(plan, {'reference': False, 'macros': [entry]})
        for action in ('integrate', 'tapeout-export'):
            failure = log / f'expected-feedback-{kind}-{action}.log'
            expect_feedback([*options, action, f'TAPEOUT_OUTPUT={handoff}'], failure, 1, lock)
            assert not handoff.exists()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--commit', required=True)
    parser.add_argument('--verilator', default='verilator')
    parser.add_argument('--firmware', action='store_true',
                        help='exercise reference firmware alongside the exported Kit template')
    args = parser.parse_args()
    root = pll.ROOT
    log = root / 'build' / ('reference-kit-test' if args.firmware else 'kit-test')
    log.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=log) as tmp:
        work = Path(tmp)
        kit = work / 'kit'
        run(['git', 'init', str(kit)], work, log / 'init.log', 30)
        run(['git', 'fetch', '--depth=1', args.repo, args.commit], kit, log / 'fetch.log', 180)
        run(['git', 'checkout', '--detach', args.commit], kit, log / 'checkout.log', 30)
        make = ['make', f'PYTHON={sys.executable}', f'VERILATOR={args.verilator}']
        run([*make, 'init', 'export'], kit, log / 'template-export.log', 240)
        archive, = (kit / 'dist').glob('*.tar')
        package = archive.relative_to(work).as_posix()
        assert 'clock' not in read_json(kit / 'macro.json')
        plan = work / 'assembly.json'
        if args.firmware:
            # The template reads one pad and drives another. It must never
            # disturb the board's UART or GPIO inputs while slot 0 is active.
            write_json(plan, {'reference': True, 'macros': [{'slot': 1, 'rtl_export': package}]})
            options = [*make, f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={work / "assembly"}']
            run([*options, 'integrate'], root, log / 'integrate.log', 360)
            lock = work / 'assembly/assembly.lock.json'
            before = lock.read_bytes()
            assert read_json(lock)['validation']['artifacts']
            subprocess.run([*options, 'reference-test'], cwd=root, check=True)
            assert lock.read_bytes() == before, 'reference tests changed assembly validation'
            print('REFERENCE KIT PASS: inactive template alongside reference firmware')
            return

        for label, reference, ref_pll, slots in [
            ('solo', False, False, [1]),
            ('repeated', False, False, [7, 1, 31]),
            ('shared', True, True, [1]),
        ]:
            write_json(plan, {'reference': reference, 'macros': [
                {'slot': i, 'rtl_export': package} for i in slots]})
            out = work / label
            options = [f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={out}', f'REFERENCE_PLL={int(ref_pll)}']
            run([*make, *options, 'lint', 'integrate'], root, log / f'{label}-integrate.log', 360)
            lock = read_json(out / 'assembly.lock.json')
            assert lock['interface'] == 'mpc109-v1'
            assert lock['pll'] == pll.COMMIT and all('clock' not in e for e in lock['slots'])
            assert len({e['artifact'] for e in lock['slots']}) == 1
            handoff = work / f'{label}-handoff'
            run([*make, *options, 'tapeout-export', f'TAPEOUT_OUTPUT={handoff}'],
                root, log / f'{label}-export.log', 180)
            metadata = read_json(handoff / 'tapeout.lock.json')
            assert metadata['validation'] == lock['validation']
            result, = metadata['validation']['artifacts'].values()
            assert result == {'status': 'passed', 'views_tested': ['rtl'], 'tests': ['smoke']}
            assert metadata['interface'] == lock['interface']
            assert metadata['management'] == lock['management']
            assert metadata['management']['pins'] == ['mgmt_en', 'mgmt_rx', 'mgmt_tx']
            assert metadata['management']['config_pins'] == ['pll_en', 'pll_cfg[2:0]', 'slot_sel[4:0]']
            assert 'slot_reset_pins' not in metadata and 'reset_pins' not in metadata['pll']
            assert metadata['io_pad_by_bit'] == [(bit + 7) % 73 if bit < 73 else bit for bit in range(109)]
            simulate_pads(handoff, log, label, slot7=7 in slots, slot31=31 in slots,
                          reference=reference, ref_pll=ref_pll)

        check_netlist_io(work, log, make, package, read_json(kit / 'macro.json')['uid'])
        check_boundary_rejections(work, log, kit, make, out)

        # Test the lint path independently of the functional smoke bench.
        rtl = kit / 'rtl/MacroTop.sv'
        text = rtl.read_text()
        assert text.count('io_in[2]') == 1
        for bit, feedback in (
            (1, text.replace('io_in[2]', '~io_in[1]')),
            (108, text.replace("107'b0", "~io_in[108], 106'b0").replace("109'b11", "{1'b1, 108'b11}")),
        ):
            rtl.write_text(feedback)
            bad = export_rtl(kit, *prepare(kit))
            write_json(plan, {'reference': False, 'macros': [
                {'slot': i, 'rtl_export': bad.relative_to(work).as_posix()} for i in (1, 31)]})
            failure = log / f'expected-feedback-{bit}.log'
            expect_feedback([*make, 'lint', f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={out}',
                             'REFERENCE_PLL=0'], failure, bit, out / 'assembly.lock.json')
    print('KIT INTEGRATION PASS: single export, repeated slots, RTL and netlist feedback rejection, user and shared PLL pads')


if __name__ == '__main__':
    main()

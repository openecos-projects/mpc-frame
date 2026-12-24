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
            write_json(plan, {'reference': True, 'macros': [{'slot': 42, 'rtl_export': package}]})
            subprocess.run([*make, 'reference-test', f'ASSEMBLY={plan}',
                            f'ASSEMBLY_OUTPUT={work / "assembly"}'], cwd=root, check=True)
            print('REFERENCE KIT PASS: inactive template alongside reference firmware')
            return

        for label, reference, ref_pll, slots in [
            ('solo', False, False, [42]),
            ('repeated', False, False, [7, 42, 127]),
            ('shared', True, True, [42]),
        ]:
            write_json(plan, {'reference': reference, 'macros': [
                {'slot': i, 'rtl_export': package} for i in slots]})
            out = work / label
            options = [f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={out}', f'REFERENCE_PLL={int(ref_pll)}']
            run([*make, *options, 'lint', 'integrate'], root, log / f'{label}-integrate.log', 360)
            lock = read_json(out / 'assembly.lock.json')
            assert lock['interface'] == 'mpc73-v1'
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
            assert metadata['slot_reset_pins'] == [6, 0]
            assert metadata['io_pad_by_bit'] == [(bit + 7) % 73 for bit in range(73)]
            simulate_pads(handoff, log, label, slot7=7 in slots, slot127=127 in slots,
                          reference=reference, ref_pll=ref_pll)

        # Test the lint path independently of the functional smoke bench.
        rtl = kit / 'rtl/MacroTop.sv'
        text = rtl.read_text()
        assert text.count('io_in[2]') == 1
        for bit, feedback in (
            (1, text.replace('io_in[2]', '~io_in[1]')),
            (72, text.replace("71'b0", "~io_in[72], 70'b0").replace("73'b11", "{1'b1, 72'b11}")),
        ):
            rtl.write_text(feedback)
            bad = export_rtl(kit, *prepare(kit))
            write_json(plan, {'reference': False, 'macros': [
                {'slot': i, 'rtl_export': bad.relative_to(work).as_posix()} for i in (42, 127)]})
            failure = log / f'expected-feedback-{bit}.log'
            previous = (out / 'assembly.lock.json').read_bytes()
            try:
                run([*make, 'lint', f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={out}',
                     'REFERENCE_PLL=0'], root, failure, 180)
            except MacroError:
                detail = failure.read_text()
                if 'UNOPTFLAT' not in detail or f'MacroIoLint.io_in[{bit}]' not in detail:
                    raise
                assert (out / 'assembly.lock.json').read_bytes() == previous
            else:
                raise AssertionError(f'same-pin combinational feedback escaped lint on bit {bit}')
    print('KIT INTEGRATION PASS: single export, repeated slots, feedback rejection, user and shared PLL pads')


if __name__ == '__main__':
    main()

"""Test the pinned User Kit template with the actual Frame CLI and chip pads."""
import argparse
from pathlib import Path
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
    args = parser.parse_args()
    root = pll.ROOT
    log = root / 'build/kit-test'
    log.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=log) as tmp:
        work = Path(tmp)
        kit = work / 'kit'
        run(['git', 'init', str(kit)], work, log / 'init.log', 30)
        run(['git', 'fetch', '--depth=1', args.repo, args.commit], kit, log / 'fetch.log', 180)
        run(['git', 'checkout', '--detach', args.commit], kit, log / 'checkout.log', 30)
        make = ['make', f'PYTHON={sys.executable}', f'VERILATOR={args.verilator}']
        run([*make, 'init', 'export'], kit, log / 'board-export.log', 240)
        board, = (kit / 'dist').glob('*.tar')
        manifest = kit / 'macro.json'
        initial = read_json(manifest)
        write_json(manifest, {**initial, 'clock': {'source': 'pll'}})
        run([*make, 'export'], kit, log / 'pll-export.log', 240)
        fast, = set((kit / 'dist').glob('*.tar')) - {board}
        plan = work / 'assembly.json'
        for label, reference, use_pll, slots in [
            ('board', False, False, [42, 127]),
            ('board-ref', True, False, [7, 42, 127]),
            ('solo', False, True, [42]),
            ('shared', True, True, [42]),
        ]:
            ref_pll = reference and use_pll
            package = (fast if use_pll else board).relative_to(work).as_posix()
            write_json(plan, {'reference': reference, 'macros': [
                {'slot': i, 'rtl_export': package} for i in slots]})
            out = work / label
            options = [f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={out}', f'REFERENCE_PLL={int(ref_pll)}']
            run([*make, *options, 'lint', 'integrate'], root, log / f'{label}-integrate.log', 360)
            lock = read_json(out / 'assembly.lock.json')
            assert lock['pll_slots'] == (([0] if ref_pll else []) + slots if use_pll else [])
            if use_pll:
                handoff = work / f'{label}-handoff'
                run([*make, *options, 'tapeout-export', f'TAPEOUT_OUTPUT={handoff}'],
                    root, log / f'{label}-export.log', 180)
                simulate_pads(handoff, log, label, reference=reference, ref_pll=ref_pll)

        # Test the lint path independently of the functional smoke bench.
        write_json(manifest, initial)
        rtl = kit / 'rtl/MacroTop.sv'
        text = rtl.read_text()
        assert text.count('io_in[2]') == 1
        rtl.write_text(text.replace('io_in[2]', '~io_in[1]'))
        bad = export_rtl(kit, *prepare(kit))
        write_json(plan, {'reference': False, 'macros': [
            {'slot': i, 'rtl_export': bad.relative_to(work).as_posix()} for i in (42, 127)]})
        failure = log / 'expected-feedback.log'
        try:
            run([*make, 'lint', f'ASSEMBLY={plan}', f'ASSEMBLY_OUTPUT={work / "bad"}',
                 'REFERENCE_PLL=0'], root, failure, 180)
        except MacroError:
            if 'UNOPTFLAT' not in failure.read_text() or 'MacroIoLint.io_in[1]' not in failure.read_text():
                raise
        else:
            raise AssertionError('same-pin combinational feedback escaped lint')
    print('KIT INTEGRATION PASS: repeated board slots, feedback rejection, user and shared PLL pads')


if __name__ == '__main__':
    main()

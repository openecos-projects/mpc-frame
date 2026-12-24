"""Test a relocated PLL handoff with a complete reference and a user RTL slot."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import tempfile

from export_tapeout import export
from integrate import libraries
from mpc_macro.macro_contract import read_json, write_json
from mpc_macro.simulation import run
import pll


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verilator', default='verilator')
    args = parser.parse_args()
    root = pll.ROOT
    work = root / 'build/pll'
    work.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work) as temp:
        path = Path(temp)
        user = path / 'user'
        shutil.copytree(root / 'integration/tests/technology/macro', user)
        write_json(user / 'macro.json', {'uid': 'b' * 32, 'rtl': {'sources': ['MacroTop.sv']},
                                          'tests': [{'name': 'cells', 'top': 'MacroTb', 'sources': ['MacroTb.sv']}]})
        run([sys.executable, '-m', 'mpc_macro.macro', '--root', str(user),
             '--verilator', args.verilator, 'export'], user, work / 'user.log', 180)
        archive, = (user / 'dist').glob('*.tar')
        manifest = path / 'slots.json'
        write_json(manifest, {'reference': True, 'macros': [
            {'slot': 7, 'rtl_export': str(archive.relative_to(path))}]})
        original = export(root, manifest, path / 'original',
                          libraries(root, root / 'integration/libraries.json'), reference_pll=True,
                          verilator=args.verilator)
        pkg = original.rename(path / 'relocated')
        pll.verify(pkg / 'pll')
        lock = read_json(pkg / 'tapeout.lock.json')
        assert lock['pll']['commit'] == pll.COMMIT
        assert lock['slots'][0]['view'] == 'rtl'
        assert '100000000' in (pkg / 'reference/generated/soc_pkg.sv').read_text()
        simulation = (pkg / 'simulation.f').read_text()
        synthesis = (pkg / 'synthesis.f').read_text()
        assert 'PLL_TOP.behavioral.v' in simulation and 'checks/PLL_TOP.sv' not in simulation
        assert 'PLL_TOP.behavioral.v' not in synthesis and 'checks/PLL_TOP.sv' in synthesis
        assert (pkg / 'checks/PLL_TOP.sv').read_text().startswith('(* blackbox *)')
        run([os.environ.get('IVERILOG', 'iverilog'), '-g2012', '-gno-assertions', '-s',
             'FramePllPadsTb', '-o', str(work / 'pads.vvp'), '-f', 'simulation.f',
             str(root / 'integration/tests/pll/FramePllPadsTb.sv')], pkg, work / 'compile.log', 180)
        run([os.environ.get('VVP', 'vvp'), str(work / 'pads.vvp')], pkg, work / 'pads.log', 90)
        run([args.verilator, '--lint-only', '--timing', '--timescale', '1ns/1ps',
             '--top-module', 'FrameTop', '-F', 'elaboration.f'], pkg, work / 'elaboration.log', 180)
    print('PLL MIXED HANDOFF PASS')


if __name__ == '__main__':
    main()

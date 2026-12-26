"""Exercise UART control and the slot-0 reference on an ECC simulation netlist."""
import argparse
import gzip
import json
import os
from pathlib import Path
import re
import shutil

from mpc_macro.simulation import run
import bootrom
from ecc_flow import check_rom_cell, load_steps, verify_rom
from management import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'[A-Za-z0-9_-]+', args.name):
        parser.error('invalid ECC run name')
    project = ROOT / 'build/ecc' / args.name
    handoff = project / 'handoff'
    lock = json.loads((handoff / 'tapeout.lock.json').read_text())
    if not lock['reference'] or lock['slots']:
        parser.error('requires the reference in slot 0 and no user macros')
    step = load_steps(project / 'impl')['synthesis']
    if step['state'] != 'Success':
        parser.error('ECC synthesis must complete first')
    verify_rom(project, json.loads((project / 'inputs.json').read_text()))
    check_rom_cell(project / 'impl' / step['directory'] / 'feature/synthesis_stat.json')
    rom = project / 'rom'
    source = project / 'impl' / step['directory'] / 'output/FrameTop_synthesis_sim.v.gz'
    work = ROOT / 'build/management/mapped' / args.name
    work.mkdir(parents=True, exist_ok=True)
    netlist = work / 'FrameTop_synthesis_sim.v'
    with gzip.open(source, 'rb') as src, netlist.open('wb') as dest:
        shutil.copyfileobj(src, dest)
    fixture = ROOT / 'integration/tests/management'
    binary = work / 'mapped.vvp'
    run([os.getenv('IVERILOG', 'iverilog'), '-g2012', '-gno-assertions', '-s', 'MappedReferenceTb',
         '-I', str(fixture), '-o', str(binary), 'checks/timescale.svh',
         str(rom / (bootrom.CELL + '.v')), 'pll/verilog/PLL_TOP.behavioral.v', 'models/IC055L_GPIO3P3V_CDG.v',
         'models/ics55-9t-basic.sv', str(netlist), str(fixture / 'MappedReferenceTb.sv')],
        handoff, work / 'compile.log', 180)
    log = work / 'simulation.log'
    # The original compiler model loads <cell>.romcode from the working directory.
    run([os.getenv('VVP', 'vvp'), str(binary)], rom, log, 2400)
    output = log.read_text()
    if ('BUS CONFLICT' in output or 'Error_Message' in output
            or 'ECC MAPPED MANAGEMENT / SLOT 0 PASS' not in output):
        raise SystemExit(f'Mapped management test failed, see {log}')
    print(f'ECC MAPPED REFERENCE PASS {args.name} (functional only)')


if __name__ == '__main__':
    main()

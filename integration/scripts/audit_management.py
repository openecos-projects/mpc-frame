"""Verify the management interface on a completed ECC filled-DEF run."""
import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import re

import ecc_flow
import management
from frame_io import IO_PAD_BY_BIT, IO_WIDTH, SLOT_BITS


def signals():
    pads = {
        'clock': ('u_frame_clock_pad.u_pad', 'POSCXFR', 'XIN'),
        'reset': ('u_reset_pad.u_pad', 'PDISDU', 'PAD'),
        'mgmt_en': ('u_mgmt_en.u_pad', 'PDISDU', 'PAD'),
        'mgmt_rx': ('u_mgmt_rx.u_pad', 'PDISDU', 'PAD'),
        'mgmt_tx': ('u_mgmt_tx.u_pad', 'PDBSDU', 'PAD'),
    }
    config = [*(f'slot_sel_{i}' for i in range(SLOT_BITS)), 'pll_od_0', 'pll_od_1', 'pll_select',
              *(f'pll_n_{i}' for i in range(8)), 'pll_bp', 'pll_en']
    for index, port in enumerate(config):
        pads[port] = (f'g_cfg[{index}].u_cfg_pad.u_pad', 'PDISDU', 'PAD')
    for index in range(IO_WIDTH):
        pads[f'user_io_{index}'] = (f'g_frame_io[{index}].u_user_io_pad.u_pad', 'PDBSDU', 'PAD')
    return pads


def check_pads(layout, slots):
    pads = signals()
    fixed, ports, nets, gates = Counter(), Counter(), Counter(), []
    with gzip.open(layout, 'rt') as stream:
        for raw in stream:
            if not raw.lstrip().startswith('- '):
                continue
            line = raw.strip().replace('\\', '')
            tokens = line.split()
            if len(tokens) < 3:
                continue
            name, kind = tokens[1:3]
            if kind in ('PDBSDU', 'PDISDU', 'POSCXFR') and tokens[3:5] == ['+', 'FIXED']:
                fixed[name, kind] += 1
            elif kind == 'CKGTX1_9TSVT':
                match = re.fullmatch(r'g_design_clock\[(\d+)\]\.g_present\.u_clock_gate\.u_icg', name)
                if not match:
                    raise ValueError(f'unexpected clock gate {name}')
                gates.append(int(match[1]))
            elif name in pads:
                cell, master, pin = pads[name]
                direction = 'OUTPUT' if name == 'mgmt_tx' else (
                    'INOUT' if master == 'PDBSDU' else 'INPUT')
                if tokens[2:8] == ['+', 'NET', name, '+', 'DIRECTION', direction]:
                    ports[name] += 1
                if tokens[2:] == ['(', 'PIN', name, ')', '(', cell, pin, ')']:
                    nets[name] += 1
    if sorted(gates) != sorted(slots):
        raise ValueError(f'clock gates {gates} differ from occupied slots {slots}')
    for label, expected, actual in (
            ('fixed pads', Counter((cell, master) for cell, master, _ in pads.values()), fixed),
            ('port directions', Counter(pads.keys()), ports),
            ('pin connections', Counter(pads.keys()), nets)):
        if expected != actual:
            raise ValueError(f'{label} missing {expected - actual}, extra {actual - expected}')
    return len(nets)


def audit(project):
    result = ecc_flow.check_drc(project)
    if json.loads((project / 'drc-summary.json').read_text()) != result:
        raise ValueError('ECC summary changed')
    handoff = project / 'handoff'
    lock = json.loads((handoff / 'tapeout.lock.json').read_text())
    if (lock['interface'] != 'mpc94-v1' or lock['management'] != management.CONTRACT
            or lock['io_pad_by_bit'] != IO_PAD_BY_BIT):
        raise ValueError('unexpected management or user IO contract')
    for name, expected in lock['files'].items():
        if ecc_flow.digest(handoff / name) != expected:
            raise ValueError(f'handoff changed at {name}')
    if (handoff / 'rtl/FrameMgmtCpu.sv').read_text() != management.cpu()[1]:
        raise ValueError('management CPU differs from current NPC extraction')
    for name in (*management.RTL, 'FrameTop', 'FrameDesignControl', 'FramePllControl',
                 'FrameClockGate', 'DesignIoMux', 'FramePads'):
        rtl = Path('rtl') / (name + '.sv')
        if ecc_flow.digest(management.ROOT / 'integration' / rtl) != lock['files'][str(rtl)]:
            raise ValueError(f'frame RTL differs from {name}')
    inputs = json.loads((project / 'inputs.json').read_text())
    pdk = Path(os.getenv('ICS55_PDK_ROOT', inputs['pdk_root']))
    ecc = Path(os.getenv('ECC', inputs['ecc']))
    if (ecc_flow.pdk_inputs(pdk) != inputs['pdk'] or ecc_flow.digest(ecc) != inputs['ecc_sha256']
            or ecc_flow.digest(Path(ecc_flow.__file__)) != inputs['runner_sha256']):
        raise ValueError('PDK, ECC or runner mismatch')
    slots = ([0] if lock['reference'] else []) + [entry['slot'] for entry in lock['slots']]
    step = ecc_flow.load_steps(project / 'impl')['synthesis']
    stats = project / 'impl' / step['directory'] / 'feature/synthesis_stat.json'
    cells = json.loads(stats.read_text())['design']['num_cells_by_type']
    expected = Counter(master for _, master, _ in signals().values())
    expected.update({'CKGTX1_9TSVT': len(slots), 'PLL_TOP': 1})
    if any(cells.get(master, 0) != count for master, count in expected.items()):
        raise ValueError('unexpected synthesized pad, PLL or clock gate count')
    count = check_pads(project / result['checked_def'], slots)
    return {'project': project.name, 'slots': sorted(slots), 'signal_pads_checked': count,
            'cells': expected, 'pdk_inputs': len(inputs['pdk']), 'handoff_files': len(lock['files']),
            'ecc_sha256': inputs['ecc_sha256'], 'def_sha256': result['sha256'][result['checked_def']],
            'violations': result['violations'], 'lvs_connected': result['lvs_connected'],
            'gds_verified': result['gds_verified']}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', required=True)
    name = parser.parse_args().name
    if not re.fullmatch(r'[A-Za-z0-9_-]+', name):
        parser.error('invalid ECC run name')
    print(json.dumps(audit(management.ROOT / 'build/ecc' / name), indent=2, sort_keys=True))

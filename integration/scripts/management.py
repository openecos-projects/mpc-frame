"""Build a private, synthesis-only NPC view without modifying the slot-0 source."""
import argparse
import hashlib
from functools import lru_cache
from pathlib import Path

import bootrom
from frame_io import SLOT_BITS
from mpc_macro.svtools import declarations, emit, parse_text

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'integration/reference/hw/ip/core/NPC-bstage.sv'
SHA = 'd029f6e826dc49bc0ccebba2df3abedc3bb8a61707f67e44934bc5aa6618e4fd'
RTL = ('FrameUart', 'FrameManager', 'FramePllDecode', 'FramePllPreset', 'FrameConfigControl')
CONTRACT = {'cpu': 'FrameMgmt_NPC', 'npc_sha256': SHA, 'rom': bootrom.contract(), 'board_hz': 50000000,
            'uart_baud': 115200, 'framing': '8N1', 'word_bits': 32, 'profile_bits': 20,
            'slot_bits': SLOT_BITS, 'reserved_mask': 0x60,
            'config_pins': ['pll_en', 'pll_cfg[2:0]', 'slot_sel[4:0]'],
            'pins': ['mgmt_en', 'mgmt_rx', 'mgmt_tx']}


@lru_cache(maxsize=1)
def cpu():
    source = SOURCE.read_bytes()
    head, marker, tail = source.partition(b'\nmodule Top(')
    if (hashlib.sha256(source).hexdigest() != SHA or not marker
            or b'\nmodule NPC(' not in head or b'\nmodule ' in tail):
        raise ValueError('Review management CPU extraction against the reference NPC source')
    tree = parse_text('`define SYNTHESIS 1\n' + head.decode() + '\n')
    names = {name: 'FrameMgmt_' + name for name in declarations(tree)}
    return set(names.values()), emit(tree, names)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    dest = parser.parse_args().output
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(cpu()[1])

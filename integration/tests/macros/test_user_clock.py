"""Clock selection belongs to the SoC, independent of the slot and export."""
import os
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

from fixtures import ROOT, fixture
from mpc_macro.macro import export_rtl, prepare
from mpc_macro.macro_contract import MacroError, write_json
import integrate
import pll


class UserClockTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = self.root / 'assembly.json'

    def resolve(self, *macros, reference=True):
        write_json(self.plan, {'reference': reference, 'macros': list(macros)})
        config, entries, _ = integrate.assembly(self.root, self.plan, {})
        return config, entries

    def test_repeated_user_export_and_clock_conflict(self):
        user = self.root / 'user'
        fixture(user, 'c' * 32, 23)
        path = export_rtl(user, *prepare(user)).relative_to(self.root).as_posix()
        one = {'slot': 1, 'rtl_export': path}
        config, entries = self.resolve(dict(one, slot=31), one)
        self.assertEqual([entry['slot'] for entry in entries], [1, 31])
        self.assertEqual(entries[0]['artifact'], entries[1]['artifact'])
        self.assertNotIn('clock', entries[0])
        self.assertEqual(integrate.reference_hz(config, True), 100000000)
        with self.assertRaisesRegex(MacroError, 'clock'):
            self.resolve(dict(one, clock={'source': 'board'}))

    def test_user_only_signal_netlist(self):
        (self.root / 'design.v').write_text("""module Chip(
input wire clock, reset, input wire [108:0] io_in, output wire [108:0] io_out, io_oe);
assign io_out = io_in;
assign io_oe = 109'b0;
endmodule
""")
        item = {'slot': 7, 'uid': 'a' * 32, 'cell': 'Chip', 'netlist': 'design.v'}
        config, direct = self.resolve(item, reference=False)
        self.assertNotIn('clock', direct[0])
        self.assertIsNone(integrate.reference_hz(config, False))
        with self.assertRaisesRegex(MacroError, 'clock'):
            self.resolve(dict(item, clock={'source': 'pll'}), reference=False)
        with self.assertRaisesRegex(MacroError, 'REFERENCE_PLL'):
            integrate.reference_hz(config, True)

    def test_timing_targets(self):
        for spec, hz in [('bp', 25000000), ('32,0,3', 100000000), ('24,0,2', 150000000),
                         ('32,0,2', 200000000), ('20,1,2', 250000000), ('24,1,2', 300000000),
                         ('28,0,1', 350000000), ('32,0,1', 400000000)]:
            with self.subTest(spec=spec), patch.dict('os.environ', PLL_TIMING=spec):
                self.assertEqual(pll.timing_profile()['hz'], hz)
        for spec in ('', '16,1,0', '19,0,0', '49,0,0', '25,1,0', '32,0,4', '32,2,0', '32.0,0,0',
                     '20,0,3', '17,1,2', '24,1,0', '20,1,3', '36,0,1'):
            with self.subTest(spec=spec), patch.dict('os.environ', PLL_TIMING=spec):
                with self.assertRaisesRegex(ValueError, 'PLL_TIMING'):
                    pll.timing_profile()

    def test_uart_and_timing_cover_the_same_integer_profiles(self):
        host = runpy.run_path(str(ROOT / 'integration/management/host.py'))
        settings = {}
        with patch.dict('os.environ'):
            for bits in range(2048):
                n, sel, od = bits >> 3, (bits >> 2) & 1, bits & 3
                spec = f'{n},{sel},{od}'
                os.environ['PLL_TIMING'] = spec
                try:
                    target = pll.timing_profile()
                except ValueError:
                    with self.assertRaises(ValueError, msg=spec):
                        host['encode'](0, spec)
                    continue
                self.assertEqual(host['encode'](0, spec), (0x1000 | bits) << 7)
                settings[spec] = target['hz']
        self.assertEqual(len(settings), 13)
        self.assertEqual({int(mhz) for mhz in host['PRESETS']}, set(range(100, 401, 50)))
        for mhz, spec in host['PRESETS'].items():
            self.assertEqual(settings[spec], int(mhz) * 1000000)
            self.assertEqual(host['encode'](1, mhz), host['encode'](1, spec))

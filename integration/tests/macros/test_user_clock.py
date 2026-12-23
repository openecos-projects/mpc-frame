"""Clock selection belongs to the SoC, independent of the slot and export."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fixtures import fixture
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
        one = {'slot': 42, 'rtl_export': path}
        config, entries = self.resolve(dict(one, slot=127), one)
        self.assertEqual([entry['slot'] for entry in entries], [42, 127])
        self.assertEqual(entries[0]['artifact'], entries[1]['artifact'])
        self.assertNotIn('clock', entries[0])
        self.assertEqual(integrate.reference_hz(config, True), 100000000)
        with self.assertRaisesRegex(MacroError, 'clock'):
            self.resolve(dict(one, clock={'source': 'board'}))

    def test_user_only_signal_netlist(self):
        (self.root / 'design.v').write_text("""module Chip(
input wire clock, reset, input wire [72:0] io_in, output wire [72:0] io_out, io_oe);
assign io_out = io_in;
assign io_oe = 73'b0;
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
        for spec, hz in [('bp', 25000000), ('32,0,3', 100000000), ('20,0,3', 62500000),
                         ('17,1,2', 212500000), ('24,1,0', 1200000000)]:
            with self.subTest(spec=spec), patch.dict('os.environ', PLL_TIMING=spec):
                self.assertEqual(pll.timing_profile()['hz'], hz)
        for spec in ('', '16,1,0', '19,0,0', '49,0,0', '25,1,0', '32,0,4', '32,2,0', '32.0,0,0'):
            with self.subTest(spec=spec), patch.dict('os.environ', PLL_TIMING=spec):
                with self.assertRaisesRegex(ValueError, 'PLL_TIMING'):
                    pll.timing_profile()

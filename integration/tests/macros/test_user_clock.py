"""Clock selection must survive both user export and private netlist staging."""
from pathlib import Path
import tempfile
import unittest

from fixtures import fixture
from mpc_macro.macro import export_rtl, prepare
from mpc_macro.macro_contract import MacroError, read_json, write_json
import integrate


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
        manifest = user / 'macro.json'
        write_json(manifest, {**read_json(manifest), 'clock': {'source': 'pll'}})
        path = export_rtl(user, *prepare(user)).relative_to(self.root).as_posix()
        one = {'slot': 42, 'rtl_export': path}
        config, entries = self.resolve(dict(one, slot=127), one)
        self.assertEqual(integrate.pll_slots(config, entries, False), [42, 127])
        self.assertEqual(integrate.pll_slots(config, entries, True), [0, 42, 127])
        with self.assertRaisesRegex(MacroError, 'clock does not match'):
            self.resolve(dict(one, clock={'source': 'board'}))

    def test_user_only_signal_netlist(self):
        (self.root / 'design.v').write_text("""module Chip(
input wire clock, reset, input wire [65:0] io_in, output wire [65:0] io_out, io_oe);
assign io_out = io_in;
assign io_oe = 66'b0;
endmodule
""")
        item = {'slot': 7, 'uid': 'a' * 32, 'cell': 'Chip', 'netlist': 'design.v'}
        config, direct = self.resolve(item, reference=False)
        self.assertEqual(direct[0]['clock'], {'source': 'board', 'frequency_mhz': 50})
        self.assertEqual(integrate.pll_slots(config, direct, False), [])
        config, fast = self.resolve(dict(item, clock={'source': 'pll'}), reference=False)
        self.assertNotEqual(direct[0]['artifact'], fast[0]['artifact'])
        self.assertEqual(integrate.pll_slots(config, fast, False), [7])
        with self.assertRaisesRegex(MacroError, 'REFERENCE_PLL'):
            integrate.pll_slots(config, fast, True)

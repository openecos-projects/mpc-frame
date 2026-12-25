"""Check independent chip ports, management isolation and the ECC pad audit."""
from collections import Counter
import gzip
from pathlib import Path
import tempfile
import unittest

from fixtures import ROOT
from audit_management import check_pads, signals
import management


class ManagementTest(unittest.TestCase):
    def test_independent_cpu_namespace(self):
        names, source = management.cpu()
        self.assertTrue(all(name.startswith('FrameMgmt_') for name in names))
        self.assertIn('FrameMgmt_NPC', names)
        self.assertNotIn('FrameMgmt_Top', names)
        self.assertNotIn('module Top(', source)
        self.assertEqual(source.count('module FrameMgmt_NPC('), 1)

    def test_dedicated_pin_order(self):
        pads = signals()
        self.assertEqual(len(pads), 123)
        self.assertEqual(Counter(p[1] for p in pads.values()),
                         {'POSCXFR': 1, 'PDISDU': 12, 'PDBSDU': 110})
        self.assertEqual(pads['slot_sel_4'][0], 'g_cfg[4].u_cfg_pad.u_pad')
        self.assertEqual(pads['pll_cfg_0'][0], 'g_cfg[5].u_cfg_pad.u_pad')
        self.assertEqual(pads['pll_cfg_2'][0], 'g_cfg[7].u_cfg_pad.u_pad')
        self.assertEqual(pads['pll_en'][0], 'g_cfg[8].u_cfg_pad.u_pad')
        self.assertEqual(pads['mgmt_tx'][0], 'u_mgmt_tx.u_pad')

    def test_audit_rejects_miswired_or_missing_management_pads(self):
        rows = ['- g_design_clock[0].g_present.u_clock_gate.u_icg CKGTX1_9TSVT']
        for port, (cell, master, pin) in signals().items():
            direction = ('OUTPUT' if port == 'mgmt_tx' else
                         'INOUT' if port.startswith('user_io_') else 'INPUT')
            rows.extend([f'- {cell} {master} + FIXED ( 0 0 ) N',
                         f'- {port} + NET {port} + DIRECTION {direction}',
                         f'- {port} ( PIN {port} ) ( {cell} {pin} )'])
        good = '\n'.join(rows)
        (ROOT / "build").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
            path = Path(temp) / 'chip.def.gz'

            def check(text):
                with gzip.open(path, 'wt') as stream:
                    stream.write(text)
                return check_pads(path, [0])

            self.assertEqual(check(good), 123)
            for before, after in [('PIN mgmt_rx', 'PIN mgmt_en'),
                                  ('DIRECTION OUTPUT', 'DIRECTION INOUT'),
                                  ('u_mgmt_tx.u_pad PDBSDU', 'missing PDBSDU'),
                                  ('PIN pll_en', 'PIN slot_sel_0')]:
                with self.subTest(before=before), self.assertRaises(ValueError):
                    check(good.replace(before, after))

"""The shared PLL is always present. Its integration views must stay pinned."""
import hashlib
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from fixtures import ROOT
import pll
import ecc_flow
import integrate
from export_tapeout import export
from mpc_macro.macro_contract import MacroError


class ReferencePllTest(unittest.TestCase):
    def test_assembly_model_is_local_verified_and_repaired(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as tmp:
            path = Path(tmp)
            plan = path / 'assembly.json'
            plan.write_text('{"reference":false,"macros":[]}')
            output = path / 'assembly'
            integrate.generate(ROOT, plan, output, {})
            model = output / 'pll' / pll.MODEL
            self.assertEqual(hashlib.sha256(model.read_bytes()).hexdigest(), pll.FILES[pll.MODEL])
            sim = (output / 'simulation.f').read_text().splitlines()
            self.assertEqual(sim.count('pll/' + pll.MODEL), 1)
            self.assertNotIn(pll.MODEL, (output / 'synthesis.f').read_text())
            before = model.stat().st_ino
            integrate.generate(ROOT, plan, output, {})
            self.assertEqual(model.stat().st_ino, before)
            model.write_text('damaged')
            integrate.generate(ROOT, plan, output, {})
            self.assertEqual(hashlib.sha256(model.read_bytes()).hexdigest(), pll.FILES[pll.MODEL])

    def test_unavailable_reference_slot(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as tmp:
            path = Path(tmp)
            manifest = path / 'manifest.json'
            manifest.write_text('{"reference":false,"macros":[]}')
            with self.assertRaisesRegex(MacroError, 'requires the reference SoC'):
                export(ROOT, manifest, path / 'out', {}, reference_pll=True)

    def test_pinned_views(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as tmp:
            path = Path(tmp)
            stub = path / 'test.v'
            with patch.object(pll, 'FILES', {stub.name: hashlib.sha256(b'original').hexdigest()}):
                with self.assertRaisesRegex(ValueError, 'PLL_V02p2'):
                    pll.verify(path)
                stub.write_bytes(b'original')
                self.assertEqual(pll.verify(path), path)
                stub.write_bytes(b'changed')
                with self.assertRaisesRegex(ValueError, 'PLL_V02p2'):
                    pll.verify(path)

    def test_abstract_profile(self):
        profile = tomllib.loads(ecc_flow.technology(Path('/pdk'), True, pll_views=Path('/pll')))
        views = profile['pdk']['overrides']
        self.assertEqual(views['lefs'][-1], '/pll/lef/PLL_TOP.lef')
        self.assertEqual(views['libs'][-1], '/pll/lib/PLL_TOP_max.lib')
        self.assertFalse(any('PLL_TOP' in name for name in views['gds']))
        corners = profile['params']['sta']['liberty']
        self.assertEqual([c['path'][-1] for c in corners],
                         [f'/pll/lib/PLL_TOP_{v}.lib' for v in ('max', 'max', 'typ', 'min', 'min')])

    def test_placement_density(self):
        source = (ecc_flow.CONFIG / 'frame.toml').read_text()
        for requested, expected in [(None, 0.55), (0.25, 0.25)]:
            with self.subTest(density=requested):
                config = tomllib.loads(ecc_flow.placement_profile(source, requested))
                place = config['params']['step']['placement']['place']
                self.assertEqual(place.pop('target_density'), expected)
                legal = config['params']['step']['legalization']['legalization']
                self.assertEqual(legal['cell_padding_sites'], 3)
                self.assertEqual(config, tomllib.loads(source))
        for invalid in [0.0, -1.0, 1.01, float('nan')]:
            with self.assertRaisesRegex(ValueError, 'placement density'):
                ecc_flow.placement_profile(source, invalid)

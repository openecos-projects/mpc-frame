"""Check the management image and local compiler receipt without private views."""
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fixtures import ROOT
import bootrom


class BootRomTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.receipt = self.root / 'generation.json'
        self.record = dict(tool='rom', config=bootrom.CONFIG, name=bootrom.CELL, runtime='test',
                           versions={}, romContentSha256=bootrom.contract()['code_sha256'], files=[])
        for name in bootrom.FILES:
            content = bootrom.image() if name.endswith('.romcode') else name.encode()
            (self.root / name).write_bytes(content)
            self.record['files'].append(dict(name=name, sha256=hashlib.sha256(content).hexdigest()))
        self.receipt.write_text(json.dumps(self.record))

    def test_image_format(self):
        path = self.root / 'bad.romcode'
        for value in [b'0' * 32 + b'\n', (b'0' * 31 + b'x\n') * 256, (b'0' * 31 + b'\n') * 256]:
            path.write_bytes(value)
            with patch.object(bootrom, 'CODE', path), self.assertRaises(ValueError):
                bootrom.image()

    def test_firmware_identity_is_independent_of_macro_name(self):
        self.assertEqual(bootrom.verify(self.root)['cell'], bootrom.CELL)
        self.receipt.write_text(json.dumps(dict(self.record, romContentSha256='0' * 64)))
        with self.assertRaisesRegex(ValueError, 'firmware mismatch'):
            bootrom.verify(self.root)
        self.receipt.write_text(json.dumps(dict(self.record, config=dict(bootrom.CONFIG, mux=16))))
        with self.assertRaisesRegex(ValueError, 'configuration'):
            bootrom.verify(self.root)

    def test_reject_changed_compiler_files(self):
        for name in bootrom.FILES:
            path = self.root / name
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            with self.subTest(view=name), self.assertRaisesRegex(ValueError, 'file mismatch'):
                bootrom.verify(self.root)
            path.write_bytes(original)

    def test_synthesis_is_a_blackbox(self):
        bootrom.render(self.root)
        stub = (self.root / bootrom.STUB).read_text()
        self.assertIn('(* blackbox *) module ' + bootrom.CELL, stub)
        self.assertNotIn('always', stub)
        model = (self.root / bootrom.MODEL).read_text()
        self.assertNotIn('$readmem', model)
        self.assertIn('posedge CLK', model)
        self.assertEqual(bootrom.CODE.parent, ROOT / 'integration/management')

"""An editor save during an ECC sweep must not mix source revisions."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fixtures import ROOT
import mux_ppa


class MuxInputsTest(unittest.TestCase):
    def test_every_project_uses_the_recorded_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rtl = root / 'mux.sv'
            timing = root / 'mux.toml'
            rtl.write_bytes(b'first RTL\n')
            timing.write_bytes(b'first timing\n')
            original = (rtl.read_bytes(), timing.read_bytes())

            def initialise(project, *args):
                project.mkdir(parents=True)
                rtl.write_bytes(b'changed RTL\n')
                timing.write_bytes(b'changed timing\n')
                return project / 'process'

            with (patch.object(sys, 'argv', ['mux_ppa.py', '--rtl', str(rtl)]),
                  patch.multiple(mux_ppa, ROOT=root, CONFIG=root, initialise=initialise,
                                 environment=lambda: ('ecc', ROOT), pdk_inputs=lambda _: {},
                                 invoke=lambda *_: None, run=lambda *_: None,
                                 metrics=lambda _: {'passed': True})):
                mux_ppa.main()
            out = root / 'build/ecc/mux/current'
            info = json.loads((out / 'summary.json').read_text())
            self.assertEqual(info['rtl_sha256'], hashlib.sha256(original[0]).hexdigest())
            self.assertEqual(info['timing_sha256'], hashlib.sha256(original[1]).hexdigest())
            for case in mux_ppa.CASES:
                for corner, *_ in mux_ppa.CORNERS:
                    project = out / case / corner
                    self.assertEqual((project / 'DesignIoMux.sv').read_bytes(), original[0])
                    self.assertEqual((project / 'timing.toml').read_bytes(), original[1])
                    self.assertEqual(mux_ppa.digest(project / 'MuxBench.sv'),
                                     info['cases'][case]['wrapper_sha256'])

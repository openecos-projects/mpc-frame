"""Contract tests for ECC project generation and report handling."""
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from fixtures import ROOT
import ecc_flow
from mux_ppa import bench, metrics


class EccProjectTest(unittest.TestCase):
    def test_process_profile(self):
        directory = Path('/example/process')
        profile = tomllib.loads(ecc_flow.technology(directory, True))
        views = profile['pdk']['overrides']
        self.assertEqual(len(views['lefs']), 4)
        self.assertEqual(len(views['gds']), 5)
        self.assertIn('CKGT*', views['dont_use'])
        corners = profile['params']['sta']['liberty']
        self.assertEqual(views['libs'], corners[0]['path'])
        pinned = {row.split()[1] for row in (ecc_flow.CONFIG / 'pdk.sha256').read_text().splitlines()}
        for view, (name, temp, stdcell, io) in zip(corners, ecc_flow.CORNERS, strict=True):
            self.assertEqual((view['corner'], view['temperature']), (name, temp))
            self.assertEqual(len(view['path']), 4)
            self.assertIn(str(Path(view['path'][-1]).relative_to(directory)), pinned)
            self.assertIn(io, view['path'][-1])
            mux = tomllib.loads(ecc_flow.technology(directory, False, name))['pdk']['overrides']
            self.assertEqual(mux['libs'], view['path'][:3])
            self.assertTrue(all(stdcell in path for path in mux['libs']))

    def test_checksum_and_flat_rc_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            src = root / 'techfile/tech'
            src.mkdir(parents=True)
            path = src / 'corner.tech'
            path.write_text('process')
            manifest = root / 'sha256'
            manifest.write_text(f'{ecc_flow.digest(path)}  techfile/tech/corner.tech\n')
            ecc_flow.verify(root, manifest)
            view = ecc_flow.pdk_view(root, root / 'run')
            self.assertTrue((view / 'techfile/corner.tech').samefile(path))
            self.assertFalse((root / 'techfile/corner.tech').exists())
            path.write_text('different')
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                ecc_flow.verify(root, manifest)
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                ecc_flow.verify(root, manifest, ['unlisted.lib'])

    def test_frame_filelist(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            project = Path(name)
            args = SimpleNamespace(assembly=ROOT / 'integration/assembly.json',
                                   libraries=ROOT / 'integration/libraries.json',
                                   optimization='diff_opt')
            config = tomllib.loads(ecc_flow.frame(project, project / 'process', args))
            self.assertEqual(config['design']['top'], 'FrameTop')
            self.assertEqual(config['flow']['preset'], 'rtl2gds')
            self.assertEqual(config['flow']['skip_steps'], ['timing_optimization'])
            sources = (project / 'filelist.f').read_text().splitlines()
            self.assertEqual(sources[0], 'handoff/checks/cells.blackbox.sv')
            self.assertIn('+define+FRAME_CX55', sources)
            self.assertNotIn('+define+SYNTHESIS', sources)
            self.assertFalse(any('models/' in source for source in sources))
            for source in sources:
                if not source.startswith('+define+'):
                    self.assertTrue((project / source.removeprefix('+incdir+')).exists(), source)
            ring = json.loads((project / 'io.json').read_text())
            fillers = {item['master'] for item in ring['filler_masters']}
            self.assertNotIn('PFILL2', fillers)
            self.assertIn('PFILL1', fillers)
            self.assertEqual(ring['ring_cells'], [{'master': 'PVDDPOC', 'count': 1}])
            timing = tomllib.loads((project / 'timing.toml').read_text())
            self.assertIn('-period 20.0', timing['primary_clocks'])
            self.assertEqual(timing['timing_exceptions'], '')

    def test_ecc_failure_is_fatal_and_logs_are_preserved(self):
        with tempfile.TemporaryDirectory() as temp, patch('ecc_flow.subprocess.run') as cli:
            project = Path(temp)
            cli.return_value.returncode = 9
            with self.assertRaisesRegex(RuntimeError, 'ECC exited 9'):
                ecc_flow.run('ecc', project)
            self.assertEqual(cli.call_args.args[0], ['ecc', 'run', '--workspace', 'impl', '--plain'])
            self.assertEqual(cli.call_count, 1)
            cli.return_value.returncode = 0
            ecc_flow.run('ecc', project, '--resume')
            self.assertTrue((project / '001-run.log').is_file())
            self.assertTrue((project / '002-run.log').is_file())
            self.assertIn('--resume', cli.call_args.args[0])

    def test_signoff_is_an_independent_gate(self):
        with tempfile.TemporaryDirectory() as temp, patch('ecc_flow.subprocess.run') as cli:
            project = Path(temp)
            cli.side_effect = [SimpleNamespace(returncode=0), SimpleNamespace(returncode=6)]
            with self.assertRaisesRegex(RuntimeError, 'ECC exited 6'):
                ecc_flow.signoff('ecc', project)
            commands = [call.args[0][:3] for call in cli.call_args_list]
            self.assertEqual(commands, [['ecc', 'report', 'checklist'], ['ecc', 'signoff', 'check']])
            self.assertTrue((project / '001-signoff.log').is_file())

    def test_mux_requires_sta_and_rejects_multicycle_and_hold_failures(self):
        self.assertIn("128'h80000000000000000000000000000001", bench([0, 127], True))
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            flow = project / 'impl/home/flow.json'
            flow.parent.mkdir(parents=True)
            flow.write_text(json.dumps({'steps': [{'name': 'synthesis', 'state': 'Success',
                                                   'directory': 'synth'}]}))
            step = project / 'impl/synth'
            sta = step / 'feature/post_synthesis'
            sta.mkdir(parents=True)
            (step / 'output').mkdir()
            (step / 'output/MuxBench_synthesis.v.gz').write_bytes(b'netlist')
            (step / 'feature/synthesis_stat.json').write_text('{"design":{"area":1,"num_cells":1}}')
            with self.assertRaises(FileNotFoundError):
                metrics(project)
            qor = {'summary': {'setup': {'wns': 4, 'nvp': 0}, 'hold': {'wns': -0.01, 'nvp': 1}},
                   'design_statistics': {'cap': 0, 'fanout': 0, 'tran': 0}}
            (sta / 'qor_summary.json').write_text(json.dumps(qor))
            paths = sta / 'timing_paths.json'
            paths.write_text('{"paths":[{"analysis_type":"setup","required_ns":38.8}]}')
            with self.assertRaisesRegex(ValueError, 'one-cycle'):
                metrics(project)
            paths.write_text('{"paths":[{"analysis_type":"setup","required_ns":8.8}]}')
            self.assertFalse(metrics(project)['passed'])
            qor['summary']['hold'] = {'wns': 0.02, 'nvp': 0}
            (sta / 'qor_summary.json').write_text(json.dumps(qor))
            self.assertTrue(metrics(project)['passed'])

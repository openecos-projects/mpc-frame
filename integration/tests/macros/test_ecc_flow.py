"""Contract tests for ECC project generation and report handling."""
import gzip
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from fixtures import ROOT
import bootrom
import ecc_flow
from ics55 import STANDARD_LIBRARY, STANDARD_MODELS
from mux_ppa import bench, metrics


class EccProjectTest(unittest.TestCase):
    def test_rdl_contacts_require_a_via_on_each_same_net_segment(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
            path = Path(temp) / 'floorplan.def.gz'
            stripe = 'NEW RDL 35000 + SHAPE STRIPE ( 140000 252900 ) ( 152800 * )'
            via = 'NEW RDL 0 + SHAPE STRIPE ( 151500 252900 ) RV_6000x35000'

            def check(vss):
                text = f'SPECIALNETS 2 ;\n- VDD\n{stripe}\n{via}\n ;\n- VSS\n{vss}\n ;\nEND SPECIALNETS\n'
                path.write_bytes(gzip.compress(text.encode()))
                return ecc_flow.check_rdl_contacts(path)

            self.assertEqual(check(stripe + '\n' + via), {'VDD': 1, 'VSS': 1})
            sizer = ('      ' + stripe.replace('152800 *', '152800 252900') +
                     '\n      ' + via.replace('RDL', 'T4M2'))
            self.assertEqual(check(sizer), {'VDD': 1, 'VSS': 1})
            for bad in ['', stripe, stripe + '\n' + via.replace('151500', '153000'),
                        sizer.replace('152800 252900', '152800 252901'),
                        sizer.replace('RV_', 'VIA4_'),
                        stripe + '\n' + via.replace('252900', '342900'),
                        stripe + '\n' + via + '\n' + stripe.replace('252900', '342900')]:
                with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'VSS RDL'):
                    check(bad)

    def test_preplace_checks_both_layouts_and_drops_stale_results(self):
        with tempfile.TemporaryDirectory() as temp:
            project = Path(temp)
            summary = project / 'preplace-summary.json'
            directory = project / 'impl/05_preplace_sizer'
            (project / 'impl/home').mkdir(parents=True)
            (project / 'impl/home/flow.json').write_text(json.dumps({'steps': [
                dict(name='preplace', state='Success', directory=directory.name)]}))
            (directory / 'feature').mkdir(parents=True)
            (directory / 'output').mkdir()
            for ext in ['def', 'v']:
                (directory / f'output/FrameTop_preplace.{ext}.gz').write_bytes(gzip.compress(b'test'))
            actions = dict(added_instances=135, fixed_placement_changes=0, removed_instances=0)
            feature = directory / 'feature/preplace.step.json'
            feature.write_text(json.dumps(dict(actions=actions)))
            stripes = dict(VSS=12, VDD=12)
            floorplan = dict(rdl_stripes_with_vias=stripes)
            timing = dict(setup=dict(wns=1), hold=dict(wns=0))
            with patch.object(ecc_flow, 'run') as run, \
                    patch.object(ecc_flow, 'check_synthesis', return_value=timing), \
                    patch.object(ecc_flow, 'check_floorplan', return_value=floorplan), \
                    patch.object(ecc_flow, 'check_pll_layout', return_value='pll'), \
                    patch.object(ecc_flow, 'check_rom_layout', return_value='rom'), \
                    patch.object(ecc_flow, 'check_rdl_contacts', return_value=stripes) as contacts:
                ecc_flow.implement('ecc', project, 'preplace')
                run.assert_called_once_with('ecc', project, '--from', 'synthesis', '--to',
                                            'preplace', check_signoff=False)
                self.assertEqual(json.loads(summary.read_text())['actions'], actions)
                contacts.return_value = dict(VSS=11, VDD=12)
                with self.assertRaisesRegex(ValueError, 'RDL stripe counts'):
                    ecc_flow.implement('ecc', project, 'preplace', resume=True)
                self.assertFalse(summary.exists())
                actions['fixed_placement_changes'] = 1
                feature.write_text(json.dumps(dict(actions=actions)))
                with self.assertRaisesRegex(ValueError, 'fixed placement'):
                    ecc_flow.check_preplace(project, floorplan)

    def test_floorplan_resume_must_not_reuse_stale_success(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
            project = Path(temp)
            summary = project / 'floorplan-summary.json'
            with patch.object(ecc_flow, 'run') as run, \
                    patch.object(ecc_flow, 'check_synthesis') as synthesis, \
                    patch.object(ecc_flow, 'check_floorplan') as check:
                synthesis.return_value = {'setup': {'wns': -0.5}, 'hold': {'wns': 0.1}}
                check.return_value = {'rdl_stripes_with_vias': {'VDD': 12, 'VSS': 12}}
                ecc_flow.implement('ecc', project, 'post_floorplan')
                run.assert_called_once_with('ecc', project, '--from', 'synthesis', '--to',
                                            'post_floorplan', check_signoff=False)
                self.assertEqual(json.loads(summary.read_text()), check.return_value)
                check.side_effect = ValueError('missing VSS RDL stripes')
                with self.assertRaisesRegex(ValueError, 'missing VSS'):
                    ecc_flow.implement('ecc', project, 'post_floorplan', resume=True)
                run.assert_called_with('ecc', project, '--resume', '--to',
                                       'post_floorplan', check_signoff=False)
                self.assertFalse(summary.exists())

    def test_mapping_success_requires_both_timing_reports(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temp:
            work = Path(temp)
            (work / 'home').mkdir()
            (work / 'home/flow.json').write_text(json.dumps({'steps': [
                dict(name='synthesis', state='Success', directory='mapped')]}))
            feature = work / 'mapped/feature'
            sta = feature / 'post_synthesis'
            sta.mkdir(parents=True)
            (feature / 'synthesis_stat.json').write_text(json.dumps({
                'design': {'num_cells_by_type': {bootrom.CELL: 1}}}))
            with self.assertRaises(FileNotFoundError):
                ecc_flow.check_synthesis(work)
            summary = {'setup': {'wns': -0.5}, 'hold': {'wns': 0.1}}
            (sta / 'qor_summary.json').write_text(json.dumps({'summary': summary}))
            paths = [{'analysis_type': 'setup'}]
            (sta / 'timing_paths.json').write_text(json.dumps({'paths': paths}))
            with self.assertRaisesRegex(ValueError, 'hold'):
                ecc_flow.check_synthesis(work)
            paths.append({'analysis_type': 'hold'})
            (sta / 'timing_paths.json').write_text(json.dumps({'paths': paths}))
            self.assertEqual(ecc_flow.check_synthesis(work), summary)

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

    def test_compiler_views_and_synthesis_count(self):
        directory = Path('/example/rom')
        profile = tomllib.loads(ecc_flow.technology(Path('/pdk'), True, rom_views=directory))
        views = profile['pdk']['overrides']
        cell = bootrom.CELL
        self.assertIn(f'{directory}/{cell}.gds', views['gds'])
        self.assertIn(f'{directory}/{cell}.lef', views['lefs'])
        for row, corner in zip(profile['params']['sta']['liberty'], (
                'ss1p08v125ccmax', 'ss1p08vm40ccmax', 'tt1p2v25cctyp',
                'ff1p32vm40ccmin', 'ff1p32v125ccmin'), strict=True):
            self.assertIn(f'{directory}/{cell}_{corner}.lib', row['path'])
        with tempfile.TemporaryDirectory() as name:
            stats = Path(name) / 'synthesis_stat.json'
            for count in (0, 1, 2):
                stats.write_text(json.dumps({'design': {'num_cells_by_type': {cell: count}}}))
                if count == 1:
                    ecc_flow.check_rom_cell(stats)
                else:
                    with self.assertRaisesRegex(ValueError, 'exactly one'):
                        ecc_flow.check_rom_cell(stats)

    def test_rom_requires_one_placed_instance_and_all_signal_pins(self):
        row = f'- u_manager.u_rom {bootrom.CELL} + FIXED ( 174000 302400 ) N'
        pins = ['CEB', 'CLK', 'MARE']
        for bus, width in [('A', 8), ('MAR', 4), ('Q', 32)]:
            pins.extend(f'{bus}[{i}]' for i in range(width))
        layout = row + '\n' + ' '.join(f'( u_manager.u_rom {pin} )' for pin in pins)
        with tempfile.TemporaryDirectory() as name:
            source = Path(name) / 'placed.def.gz'
            source.write_bytes(gzip.compress(layout.encode()))
            self.assertEqual(ecc_flow.check_rom_layout(source), row)
            for broken in (layout.replace('FIXED', 'UNPLACED'), layout + '\n' + row,
                           layout.replace('Q[31]', 'Q[0]'), layout.replace('CEB', 'EN')):
                source.write_bytes(gzip.compress(broken.encode()))
                with self.assertRaises(ValueError):
                    ecc_flow.check_rom_layout(source)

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

    def frame_inputs(self, project, macros=()):
        args = SimpleNamespace(assembly=project / 'assembly.json', libraries=project / 'libraries.json',
                               optimization='diff_opt')
        args.assembly.write_text(json.dumps({'reference': True, 'macros': macros}))
        args.libraries.write_text(json.dumps({
            'default_dependencies': [STANDARD_LIBRARY],
            'libraries': [{'name': STANDARD_LIBRARY, 'functional': True,
                           'sources': [f'integration/technology/cx55/{name}' for name in STANDARD_MODELS]}]
        }))
        return args

    def test_signal_only_macro_cannot_be_implemented(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            project = Path(name)
            (project / 'slot7.v').write_text(
                "module Chip(input wire clock, reset, input wire [108:0] io_in, "
                "output wire [108:0] io_out, io_oe); assign io_out = io_in; assign io_oe = '0; endmodule\n")
            args = self.frame_inputs(project, [{'slot': 7, 'uid': 'a' * 32, 'cell': 'Chip', 'netlist': 'slot7.v'}])
            with self.assertRaisesRegex(ValueError, 'LEF, Liberty and GDS'):
                ecc_flow.frame(project, project / 'process', args)

    @patch.dict('os.environ', PLL_TIMING='20,1,2')
    def test_frame_filelist(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            project = Path(name)
            args = self.frame_inputs(project)
            config = tomllib.loads(ecc_flow.frame(project, project / 'process', args))
            self.assertEqual(config['params']['floorplan']['core_margin'], [140, 140.4])
            self.assertEqual(config['params']['macro']['placements'],
                             [dict(instance='u_pll', x=195.8, y=154.8, orientation='MX'),
                              dict(instance='u_manager.u_rom', x=174.0, y=302.4, orientation='R0')])
            self.assertEqual(config['design']['top'], 'FrameTop')
            connections = config['params']['floorplan']['pdn_generator']['global_connect']
            self.assertFalse({'AVDD', 'AVSS', 'DVDD', 'DVSS', 'DVDD_DRV', 'DVSS_DRV'} &
                             {rule['instance_pin_name'] for rule in connections})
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
            self.assertIn('pll_out -period 4.000000000', timing['primary_clocks'])
            self.assertIn('FRAME_PLL_PERIOD_NS 4.000000000',
                          (project / 'handoff/constraints/FrameTop.sdc').read_text())
            self.assertEqual(sources.count('handoff/checks/PLL_TOP.sv'), 1)
            self.assertFalse(any('FramePllSim' in item or 'PLL_TOP.behavioral' in item for item in sources))
            lock = json.loads((project / 'handoff/tapeout.lock.json').read_text())['pll']
            self.assertEqual(lock['supplies'], 'unconnected')
            self.assertEqual(lock['multiply_mhz'], list(range(100, 401, 50)))
            sim = (project / 'handoff/simulation.f').read_text().splitlines()
            self.assertEqual(sim.count(lock['simulation_model']), 1)
            self.assertEqual(sim.count('rtl/FramePllSim.sv'), 1)
            self.assertEqual(sources.count('handoff/checks/' + bootrom.STUB), 1)
            self.assertEqual(sim.count('models/' + bootrom.MODEL), 1)
            self.assertFalse(any(bootrom.STUB in item for item in sim))
            self.assertFalse(any(bootrom.MODEL in item for item in sources))
            handoff = project / 'handoff'
            record = json.loads((handoff / 'tapeout.lock.json').read_text())
            self.assertEqual(record['management']['rom'], bootrom.contract())
            self.assertEqual((handoff / 'management/control.romcode').read_bytes(), bootrom.image())
            self.assertIn('u_manager/u_rom', (handoff / 'constraints/preserve_macros.tcl').read_text())
            self.assertEqual(timing['timing_exceptions'], '')

    @patch.dict('os.environ', PLL_TIMING='bp')
    def test_user_only_pll_placement_and_bypass_constraint(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            project = Path(name)
            args = self.frame_inputs(project)
            args.assembly.write_text(json.dumps({'reference': False, 'macros': []}))
            config = tomllib.loads(ecc_flow.frame(project, project / 'process', args))
            self.assertEqual(config['params']['floorplan']['core_margin'], [140, 140.4])
            self.assertEqual(config['params']['macro']['placements'],
                             [dict(instance='u_pll', x=195.8, y=154.8, orientation='MX'),
                              dict(instance='u_manager.u_rom', x=174.0, y=302.4, orientation='R0')])
            timing = tomllib.loads((project / 'timing.toml').read_text())
            self.assertIn('pll_out -period 40.000000000', timing['primary_clocks'])
            lock = json.loads((project / 'handoff/tapeout.lock.json').read_text())
            self.assertEqual(lock['pll']['timing'], {'bp': True, 'hz': 25000000})
            self.assertIsNone(lock['reference_hz'])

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

    def test_failed_implementation_still_collects_independent_evidence(self):
        with tempfile.TemporaryDirectory() as temp, patch('ecc_flow.subprocess.run') as cli:
            project = Path(temp)
            flow = project / 'impl/home/flow.json'
            flow.parent.mkdir(parents=True)
            flow.write_text('{"steps": [{"name": "harden"}]}')
            cli.side_effect = [SimpleNamespace(returncode=code) for code in (9, 0, 4, 6)]
            with self.assertRaises(RuntimeError) as failed:
                ecc_flow.run('ecc', project, '--resume', check_signoff=True)
            self.assertEqual([call.args[0][1] for call in cli.call_args_list],
                             ['run', 'status', 'report', 'signoff'])
            self.assertEqual([line.split(',')[0] for line in str(failed.exception).splitlines()],
                             ['ECC exited 9', 'ECC exited 4', 'ECC exited 6'])
            self.assertTrue((project / '001-signoff.log').is_file())
            cli.reset_mock()
            cli.side_effect = [SimpleNamespace(returncode=0) for _ in range(2)]
            ecc_flow.run('ecc', project, '--from', 'synthesis', '--to', 'synthesis')
            self.assertEqual([call.args[0][1] for call in cli.call_args_list], ['run', 'status'])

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
        self.assertIn("32'h80000001", bench([0, 31], True))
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

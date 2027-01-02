"""Bounded ECC runs must establish a clean DRC result on the current filled DEF."""
import gzip
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fixtures import ROOT
import ecc_flow


class EccDrcTest(unittest.TestCase):
    def setUp(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        tmp = tempfile.TemporaryDirectory(dir=ROOT / 'build')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = self.root / 'build/ecc/demo'
        workspace = self.project / 'impl'
        self.flow = workspace / 'home/flow.json'
        steps = [{'name': name, 'directory': f'{i}_{name}', 'state': 'Success',
                  'resource_observation': {'attempt_id': f'run-{name}'}}
                 for i, name in enumerate(('routing', 'filler', 'lvs', 'drc'))]
        self.write(self.flow, {'steps': steps})
        self.write(self.project / 'inputs.json', {})
        self.write(self.project / 'handoff/tapeout.lock.json', {})
        self.route_telemetry = workspace / '0_routing/analysis/telemetry.json'
        self.write(self.route_telemetry, {
            'completed': True,
            'ok': True,
            'terminal_stage': 'detailed_route',
            'stages': [{
                'stage': 'detailed_route',
                'dr_drc_clean': True,
                'dr_total_violations': 0,
                'dr_within_net_violations': 0,
                'dr_among_net_violations': 0,
            }],
        })
        self.route_qor = workspace / '0_routing/analysis/qor_metrics.json'
        self.write(self.route_qor, {
            'schema_version': 3,
            'metrics': [
                {'id': 'route_dr_total_violation_count', 'value': 0},
            ],
        })
        output = workspace / '1_filler/output'
        output.mkdir(parents=True)
        self.layout = output / 'FrameTop_filler.def.gz'
        self.layout.write_bytes(gzip.compress(b'filled layout'))
        self.gds = output / 'FrameTop_filler.gds'
        self.gds.write_bytes(b'layout')
        self.merge = output / 'FrameTop_filler.merge.json'
        self.write(self.merge, {'status': 'complete', 'merged_count': 1, 'missing_count': 0,
                                'gds_sha256': ecc_flow.digest(self.gds)})
        self.verilog = output / 'FrameTop_filler.v.gz'
        self.verilog.write_bytes(gzip.compress(b'filled netlist'))
        self.capture()
        drc = workspace / '3_drc'
        self.request = drc / 'req.json'
        self.write(self.request, {'attempt_id': 'run-drc', 'inputs': {'design': {'def': str(self.layout), 'verilog': str(self.verilog)}},
                                  'design_source': {'step_directory': '1_filler', 'attempt_id': 'run-filler'}})
        self.report = drc / 'feature/drc.step.json'
        self.write(self.report, {'run': {'state': 'Success'}, 'drc': {'number': 0, 'distribution': {}},
                                 'detail_artifact': 'feature/drc_violations.json.gz'})
        self.details = drc / 'feature/drc_violations.json.gz'
        self.details.write_bytes(gzip.compress(b'[]'))
        self.checklist = drc / 'checklist.json'
        self.write(self.checklist, {'checklist': [{'id': 'quality.drc.clean', 'state': 'pass'}]})

        lvs = workspace / '2_lvs'
        self.lvs_request = lvs / 'req.json'
        self.write(self.lvs_request, {**json.loads(self.request.read_text()), 'attempt_id': 'run-lvs'})
        self.lvs_gate = lvs / 'checklist.json'
        self.write(self.lvs_gate, {'checklist': [{'id': 'quality.lvs.clean', 'state': 'pass'}]})
        self.lvs = lvs / 'feature/lvs.step.json'
        self.lvs_details = lvs / 'feature/lvs_detail.json.gz'
        self.lvs_data = {
            'run': {'state': 'Success'}, 'violation_count': 0, 'violations': [], 'violations_truncated': False,
            'entity': [{'entity': name, 'netlist': 10, 'def': 10, 'difference': 0}
                       for name in ('IO(without pg)', 'Instance', 'Net')],
            'connectivity': [{'connectivity': name, 'total': 10, 'connected': {'count': 10},
                              'open': {'count': 0}, 'short': {'count': 0}}
                             for name in ('Routing', 'Power VDD', 'Power VSS')]}
        self.update_lvs()

    def capture(self):
        workspace = self.project / 'impl'
        self.write(self.project / 'drc-inputs.json', ecc_flow.filled_inputs(workspace, ecc_flow.load_steps(workspace)))

    def update_lvs(self):
        self.write(self.lvs, self.lvs_data)
        self.lvs_details.write_bytes(gzip.compress(json.dumps(self.lvs_data).encode()))

    @staticmethod
    def write(path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    def test_bounded_run_and_resume_publish_checked_layout(self):
        def state(**updates):
            flow = json.loads(self.flow.read_text())
            for step in flow['steps']:
                step['state'] = updates.get(step['name'], step['state'])
            self.write(self.flow, flow)

        def advance(ecc, project, *args):
            if args[-1] == 'filler':
                state(filler='Success')
            elif args[-1] == 'drc':
                self.assertTrue((self.project / 'drc-inputs.json').is_file())
                state(lvs='Success', drc='Success')
            return self.flow

        with patch('ecc_flow.invoke', side_effect=advance) as cli, patch('builtins.print'):
            (self.project / 'drc-inputs.json').unlink()
            state(filler='Unstart', lvs='Unstart', drc='Unstart')
            ecc_flow.implement('ecc', self.project, 'drc')
            status = ['status', '--workspace', 'impl', '--plain']
            run = ['run', '--workspace', 'impl', '--plain', '--resume', '--to']
            self.assertEqual([list(c.args[2:]) for c in cli.call_args_list], [
                ['workspace', 'create', 'impl', '--from', 'synthesis', '--to', 'drc', '--plain'],
                [*run, 'filler'], status, [*run, 'drc'], status])
            state(drc='Incomplete')
            cli.reset_mock()
            ecc_flow.implement('ecc', self.project, 'drc', resume=True)
            self.assertEqual([list(c.args[2:]) for c in cli.call_args_list], [[*run, 'drc'], status])
            result = json.loads((self.project / 'drc-summary.json').read_text())
            self.assertEqual(result['violations'], 0)
            self.assertEqual(result['lvs_connected']['Power VDD'], 10)
            self.assertEqual(result['sha256'][result['checked_def']], ecc_flow.digest(self.layout))
            self.assertEqual(result['gds_sha256'], ecc_flow.digest(self.gds))

    def test_replaced_layout_or_netlist_cannot_be_rebound_on_resume(self):
        for path in (self.layout, self.verilog):
            original = path.read_bytes()
            path.write_bytes(gzip.compress(b'replacement'))
            with self.assertRaisesRegex(ValueError, 'pre-check digest'):
                ecc_flow.check_drc(self.project)
            with self.assertRaisesRegex(ValueError, 'changed since capture'):
                ecc_flow.implement('ecc', self.project, 'drc', resume=True)
            path.write_bytes(original)
        (self.project / 'drc-inputs.json').unlink()
        with self.assertRaisesRegex(ValueError, 'missing pre-check'):
            ecc_flow.implement('ecc', self.project, 'drc', resume=True)

    def test_archived_def_is_only_accepted_against_its_own_prior_digest(self):
        prior = self.project / 'prior.json'
        self.write(prior, ecc_flow.check_drc(self.project))
        (self.project / 'drc-inputs.json').unlink()
        audit = ecc_flow.check_drc(self.project, archived=prior)
        self.assertEqual(audit['input_binding'], 'archived_def')
        self.layout.write_bytes(gzip.compress(b'wrong layout'))
        with self.assertRaisesRegex(ValueError, 'archived'):
            ecc_flow.check_drc(self.project, archived=prior)

    def test_lvs_requires_all_rails_no_signal_faults_and_consistent_details(self):
        for row in self.lvs_data['connectivity']:
            for fault in ('open', 'short'):
                row[fault]['count'] = 1
                self.update_lvs()
                with self.assertRaisesRegex(ValueError, 'connectivity'):
                    ecc_flow.check_drc(self.project)
                row[fault]['count'] = 0
        self.lvs_data['connectivity'].pop()
        self.update_lvs()
        with self.assertRaisesRegex(ValueError, 'groups'):
            ecc_flow.check_drc(self.project)
        self.lvs_details.write_bytes(gzip.compress(json.dumps(dict(self.lvs_data, violation_count=1)).encode()))
        with self.assertRaisesRegex(ValueError, 'details'):
            ecc_flow.check_drc(self.project)

    def test_resume_uses_saved_scope_and_never_promotes_drc_to_harden(self):
        with (patch.object(ecc_flow, 'ROOT', self.root),
              patch.object(ecc_flow, 'environment', return_value=('ecc', Path('/pdk'))),
              patch.object(ecc_flow, 'pdk_inputs', return_value={}),
              patch.object(ecc_flow, 'digest', return_value='hash'),
              patch('sys.argv', ['ecc_flow.py', '--stage', 'resume', '--name', self.project.name]),
              patch.object(ecc_flow, 'verify_rom') as verify_rom,
              patch.object(ecc_flow, 'implement') as start):
            self.write(self.project / 'inputs.json', {'ecc_sha256': 'hash', 'pdk_root': '/pdk', 'pdk': {}})
            ecc_flow.main()
            verify_rom.assert_called_once_with(self.project, json.loads((self.project / 'inputs.json').read_text()))
            start.assert_called_once_with('ecc', self.project, 'drc', resume=True)

    def test_abstract_pll_requires_pinned_inputs_and_placed_macro(self):
        import pll

        self.gds.unlink()
        self.merge.unlink()
        self.write(self.project / 'inputs.json', {'pll': {'commit': pll.COMMIT, 'files': pll.FILES}})
        with self.assertRaisesRegex(ValueError, 'inconsistent PLL'):
            ecc_flow.check_drc(self.project)
        self.write(self.project / 'handoff/tapeout.lock.json', {'pll': {'commit': pll.COMMIT}})
        flow = json.loads(self.flow.read_text())
        flow['steps'].append({'name': 'synthesis', 'directory': 'synth', 'state': 'Success'})
        self.write(self.flow, flow)
        for filename in ('timing.toml', 'ecc.toml'):
            (self.project / filename).write_text('')
        stats = self.project / 'impl/synth/feature/synthesis_stat.json'
        instance = '- u_pll PLL_TOP + FIXED ( 100 200 ) N'
        pins = ' '.join(f'( u_pll {pin} )' for pin in
                        ['EN', 'BP', 'SELECT', 'REFCLK', 'CKOUT1', 'OD[0]', 'OD[1]',
                         *(f'N[{i}]' for i in range(8))])
        layout = (f'{instance}\n- VDD ( * AVDD ) ( * DVDD ) ( * DVDD_DRV )\n'
                  f'- VSS ( * AVSS ) ( * DVSS ) ( * DVSS_DRV )\n{pins}\n')
        self.layout.write_bytes(gzip.compress(layout.encode()))
        self.capture()
        with patch.object(pll, 'verify'):
            self.write(stats, {'design': {'num_cells_by_type': {}}})
            with self.assertRaisesRegex(ValueError, 'preserve'):
                ecc_flow.check_drc(self.project)
            self.write(stats, {'design': {'num_cells_by_type': {'PLL_TOP': 1}}})
            summary = ecc_flow.check_drc(self.project)
            self.assertFalse(summary['gds_verified'])
            self.assertEqual(summary['pll'], instance)
            self.assertNotIn('gds', summary)
            for missing in ('u_pll PLL_TOP', 'AVDD', 'DVSS_DRV', 'REFCLK', 'N[5]', 'CKOUT1'):
                with self.subTest(missing=missing), self.assertRaises(ValueError):
                    self.layout.write_bytes(gzip.compress(layout.replace(missing, 'missing').encode()))
                    ecc_flow.check_drc(self.project)
            self.write(self.project / 'handoff/tapeout.lock.json',
                       {'pll': {'commit': pll.COMMIT, 'supplies': 'unconnected'}})
            open_layout = f'{instance}\n{pins}\n'
            self.layout.write_bytes(gzip.compress(open_layout.encode()))
            self.capture()
            self.assertEqual(ecc_flow.check_drc(self.project)['pll_supplies'], 'unconnected')
            for pin in ('AVDD', 'AVSS', 'DVDD', 'DVSS', 'DVDD_DRV', 'DVSS_DRV'):
                for target in ('*', 'u_pll'):
                    with self.subTest(target=target, pin=pin), self.assertRaisesRegex(ValueError, 'supply'):
                        tied = open_layout + f'- RAIL ( {target} {pin} ) ;\n'
                        self.layout.write_bytes(gzip.compress(tied.encode()))
                        ecc_flow.check_pll_layout(self.layout)

    def test_successful_process_with_bad_evidence_fails(self):
        for path, key, value in [
            (self.flow, ('steps', 2, 'state'), 'Incomplete'),
            (self.lvs_gate, ('checklist', 0, 'state'), 'fail'),
            (self.lvs_request, ('inputs', 'design', 'verilog'), 'different.v.gz'),
            (self.lvs_request, ('design_source', 'attempt_id'), 'different'),
            (self.lvs, ('run', 'state'), 'Failed'),
            (self.lvs, ('violations_truncated',), True),
            (self.route_telemetry, ('completed',), False),
            (self.route_telemetry, ('terminal_stage',), 'post_gr'),
            (self.route_telemetry, ('stages', 0, 'dr_drc_clean'), False),
            (self.route_telemetry, ('stages', 0, 'dr_total_violations'), 1),
            (self.route_telemetry, ('stages', 0, 'dr_within_net_violations'), 1),
            (self.route_telemetry, ('stages', 0, 'dr_among_net_violations'), 1),
            (self.route_qor, ('metrics', 0, 'value'), 1),
            (self.route_qor, ('metrics', 0, 'value'), False),
            (self.request, ('inputs', 'design', 'def'), 'other.def'),
            (self.request, ('attempt_id',), 'stale'),
            (self.request, ('design_source', 'attempt_id'), 'stale'),
            (self.report, ('drc', 'number'), 5),
            (self.report, ('drc', 'number'), False),
            (self.report, ('run', 'state'), 'Incomplete'),
            (self.checklist, ('checklist',), []),
            (self.checklist, ('checklist', 0, 'state'), 'blocked'),
            (self.merge, ('missing_count',), 1),
            (self.merge, ('gds_sha256',), 'wrong'),
        ]:
            with self.subTest(file=path.name, key=key, value=value):
                original = path.read_bytes()
                data = item = json.loads(original)
                for part in key[:-1]:
                    item = item[part]
                item[key[-1]] = value
                self.write(path, data)
                with self.assertRaises(ValueError):
                    ecc_flow.check_drc(self.project)
                path.write_bytes(original)

    def test_inconsistent_or_missing_details_do_not_reuse_a_pass(self):
        summary = self.project / 'drc-summary.json'
        with patch('ecc_flow.invoke'), patch('builtins.print'):
            ecc_flow.implement('ecc', self.project, 'drc')
            self.assertTrue(summary.is_file())
            self.details.write_bytes(gzip.compress(b'[{"violation":"spacing"}]'))
            with self.assertRaisesRegex(ValueError, 'details'):
                ecc_flow.implement('ecc', self.project, 'drc', resume=True)
            self.assertFalse(summary.exists())
            self.details.unlink()
            with self.assertRaises(FileNotFoundError):
                ecc_flow.implement('ecc', self.project, 'drc', resume=True)
            self.assertFalse(summary.exists())

    def test_routing_accepts_qor_metrics_only_and_rejects_missing_evidence(self):
        self.route_telemetry.unlink()
        summary = ecc_flow.check_drc(self.project)
        self.assertEqual(summary['routing_violations'], 0)
        self.assertIn('impl/0_routing/analysis/qor_metrics.json', summary['sha256'])
        self.route_qor.unlink()
        with self.assertRaisesRegex(ValueError, 'routing violations'):
            ecc_flow.check_drc(self.project)

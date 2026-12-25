import copy
import io
import shutil
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from pyslang import syntax

from fixtures import ROOT, fixture, gate_netlist
from mpc_macro.macro import initialize, prepare, export_rtl, netlist
from mpc_macro.macro_contract import MacroError, cell_name, load_manifest, object_digest, read_json, write_json
from mpc_macro.macro_package import archive, seal, unpack, verify
from mpc_macro.svtools import interface, parse_group, parse_text, compile_tree, emit
import integrate


class MacroContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.user = self.root / 'user'
        fixture(self.user, 'a' * 32, 23)


    def netlist_package(self):
        gate_netlist(self.user, 'a' * 32, 23)
        state, output = prepare(self.user)
        exported = export_rtl(self.user, state, output)
        available = self.available_libraries()
        staging = self.root / 'netlist-artifact'
        integrate.stage_macro(self.user, {
            'slot': 1, 'rtl_export': exported.relative_to(self.user).as_posix(),
            'netlist': {'sources': ['backend/design.v']}, 'dependencies': ['test-cells']}, staging, available)
        package = self.root / 'netlist.tar'
        archive(staging, package)
        return package


    def available_libraries(self):
        config = self.user / 'libraries.json'
        write_json(config, {'libraries': [{'name': 'test-cells', 'sources': ['models/cells.v']}]})
        return integrate.libraries(self.user, config)


    def resolve_export(self, private, package, available):
        plan = self.root / 'export-assembly.json'
        write_json(plan, {'macros': [{'slot': 1, 'rtl_export': package.relative_to(self.root).as_posix()}]})
        return integrate.assembly(private, plan, available)[1][0]['artifact']


    def test_reject_divergent_synthesis_branch_in_imported_snapshot(self):
        package = export_rtl(self.user, *prepare(self.user))
        directory = self.root / "external"
        meta = unpack(package, directory)
        # Reproduce a legacy producer that froze the default branch only.
        header = directory / "source/rtl/config.svh"
        header.write_text("`ifdef SYNTHESIS\n`define VALUE 8'd12\n`else\n"
                          + header.read_text() + "`endif\n")
        del meta["content_sha256"]
        seal(directory, meta)
        external = self.root / "external.tar"
        archive(directory, external)
        with self.assertRaisesRegex(MacroError, "SYNTHESIS=1 changes"):
            self.resolve_export(self.root / "private", external, {})

    def test_omitted_synthesis_guarded_check_is_rejected(self):
        path = self.user / 'macro.json'
        config = read_json(path)
        config['rtl']['defines'] = {'SYNTHESIS': 1}
        write_json(path, config)
        package = export_rtl(self.user, *prepare(self.user))
        directory = self.root / 'external'
        meta = unpack(package, directory)
        tb = directory / 'source/tests/tb.sv'
        tb.write_text(tb.read_text().replace('    reset = 0;',
            '`ifndef SYNTHESIS\n    if (io_oe !== 0) $fatal(1, "OE");\n`endif\n    reset = 0;'))
        del meta['content_sha256']
        seal(directory, meta)
        external = self.root / 'external.tar'
        archive(directory, external)
        with self.assertRaisesRegex(MacroError, 'boundary tests differ from source snapshot'):
            self.resolve_export(self.root / 'private', external, {})

    def test_bare_netlist_must_not_terminate_simulation_or_hide_a_branch(self):
        source = self.user / 'rtl/design.sv'
        good = source.read_text()
        entry = {'slot': 31, 'netlist': 'rtl/design.sv', 'cell': 'MacroTop', 'uid': 'b' * 32}
        for idx, (extra, reason) in enumerate([
            ('module Idle; initial #2 $finish; endmodule', 'not allowed in macro RTL'),
            ('`ifdef SYNTHESIS\nmodule OnlyInSynth; endmodule\n`endif', 'netlist.defines.SYNTHESIS')
        ]):
            source.write_text(good + extra + '\n')
            with self.subTest(reason=reason), self.assertRaisesRegex(MacroError, reason):
                integrate.stage_macro(self.user, entry, self.root / str(idx), {})

    def test_misbound_test_from_external_export_is_rejected(self):
        path = self.user / 'rtl/design.sv'
        design = path.read_text()
        path.write_text(design + design[design.index('module MacroTop'):].replace('MacroTop', 'OldTop'))
        package = export_rtl(self.user, *prepare(self.user))
        directory = self.root / 'external'
        meta = unpack(package, directory)
        tb = directory / meta['tests'][0]['source']
        for test in (tb, directory / 'source/tests/tb.sv'):
            test.write_text(test.read_text().replace('MacroTop dut', 'OldTop dut'))
        # Model an internally consistent export from a producer without the DUT check.
        del meta['content_sha256']
        seal(directory, meta)
        external = self.root / 'external.tar'
        archive(directory, external)
        with self.assertRaisesRegex(MacroError, 'expected MacroTop, got OldTop'):
            self.resolve_export(self.root / 'private', external, {})

    def test_optional_description_roundtrip_preserves_design_identity(self):
        manifest = read_json(self.user / 'macro.json')
        del manifest['describe']
        write_json(self.user / 'macro.json', manifest)
        state, output = prepare(self.user)
        first = export_rtl(self.user, state, output)
        self.assertEqual(verify(first.with_suffix(''))['describe'], '')
        manifest['describe'] = '串口控制器\n用于边界测试'
        write_json(self.user / 'macro.json', manifest)
        described, output = prepare(self.user)
        self.assertEqual((described['uid'], described['cell'], described['rtl_sha256']),
                         (state['uid'], state['cell'], state['rtl_sha256']))
        second = export_rtl(self.user, described, output)
        self.assertNotEqual(first, second)
        identifier = self.resolve_export(self.root, second, {})
        meta = verify(self.root / 'build/macros' / identifier)
        self.assertEqual(meta['describe'], manifest['describe'])
        self.assertNotIn('name', meta)
        manifest['describe'] = None
        write_json(self.user / 'macro.json', manifest)
        with self.assertRaisesRegex(MacroError, 'describe must be a string'):
            prepare(self.user)


    def test_two_users_same_top_rejected_internal_rtl_isolated_privately(self):
        other = self.root / 'other'
        fixture(other, 'b' * 32, 71)
        first = export_rtl(self.user, *prepare(self.user))
        second = export_rtl(other, *prepare(other))
        manifest = self.root / 'assembly.json'
        def plan(second):
            write_json(manifest, {'reference': False, 'macros': [
                {'slot': slot, 'rtl_export': path.relative_to(self.root).as_posix()}
                for slot, path in [(1, first), (31, second)]]})
        plan(second)
        with self.assertRaisesRegex(MacroError, 'definition collision: MacroTop'):
            integrate.assembly(self.root, manifest, {})
        for path in (other / 'rtl/design.sv', other / 'tests/tb.sv'):
            path.write_text(path.read_text().replace('MacroTop', 'OtherMacro'))
        data = read_json(other / 'macro.json')
        write_json(other / 'macro.json', {**data, 'top': 'OtherMacro'})
        second = export_rtl(other, *prepare(other))
        plan(second)
        entries = integrate.assembly(self.root, manifest, {})[1]
        combined = ''.join(integrate.assembly_text(e) for e in entries)
        interface(combined, 'MacroTop')
        interface(combined, 'OtherMacro')
        self.assertNotIn('module fifo(', combined)
        self.assertIn('module fifo(', (other / 'build/prepared/design.sv').read_text())


    def test_escaped_owned_names_survive_package_and_integration(self):
        source = self.user / 'rtl/design.sv'
        source.write_text(source.read_text()
                          .replace('module fifo(', 'module \\fifo.impl (')
                          .replace('endmodule : fifo', 'endmodule : \\fifo.impl ')
                          .replace('fifo inner_fifo(', '\\fifo.impl inner_fifo(')
                          .replace('common_pkg', '\\common.pkg '))
        state, prepared = prepare(self.user)
        self.assertIn('fifo.impl', state['definitions'])
        self.assertIn('common.pkg', state['definitions'])
        package = export_rtl(self.user, state, prepared)
        identifier = self.resolve_export(self.root, package, {})
        meta = verify(self.root / 'build/macros' / identifier)
        self.assertNotIn('renames', meta)
        self.assertEqual(meta['cell'], state['cell'])


    def test_library_file_macros_survive_relocation_and_detect_changes(self):
        gate_netlist(self.user, 'a' * 32, 23)
        model = self.user / 'models/cells.v'
        model.write_text(model.read_text().replace('endmodule', '''
`include "元数据.svh"
`define FILE_NAME `__FILE__
`define QUOTE(x) `"x`"
initial $display("%s %s %0d /keep/literal/path", `FILE_NAME, `QUOTE(`__FILE__), `__LINE__);
endmodule
'''))
        (model.parent / '元数据.svh').write_text('localparam string HEADER = `__FILE__;\n'
                                                 'localparam int HEADER_LINE = `__LINE__;\n')
        state, prepared = prepare(self.user)
        package = export_rtl(self.user, state, prepared)
        private = self.root / 'relocated'
        shutil.copytree(model.parent, private / 'pdk/models')
        config = private / 'libraries.json'
        write_json(config, {'libraries': [{'name': 'test-cells', 'sources': ['pdk/models/cells.v']}]})
        available = integrate.libraries(private, config)
        self.assertEqual(available['test-cells'][0], state['dependencies'][0]['sha256'])
        self.assertIn('"元数据.svh"', available['test-cells'][1])
        self.assertIn('/keep/literal/path', available['test-cells'][1])
        compiled = compile_tree(parse_text(available['test-cells'][1]), 'XOR8')
        self.assertEqual(str(compiled.getRoot().topInstances[0].body.find('HEADER_LINE').value), '2')
        identifier = self.resolve_export(private, package, available)
        directory = private / 'build/macros' / identifier
        moved_model = private / 'pdk/models/cells.v'
        moved_model.write_text(moved_model.read_text().replace('assign Y=A^B', 'assign Y=A|B'))
        with self.assertRaisesRegex(MacroError, 'mismatched external library'):
            integrate.validate(directory, integrate.libraries(private, config))


    def test_mismatched_netlist_top_rejected_without_rewrite(self):
        self.netlist_package()
        path = self.user / 'backend/design.v'
        original = path.read_text().replace(cell_name({'uid': 'a'*32, 'top': 'MacroTop'}), 'WrongMacro')
        path.write_text(original)
        with self.assertRaisesRegex(MacroError, 'declared macro cell'):
            netlist(self.user, *prepare(self.user))
        self.assertEqual(path.read_text(), original)


    def test_hierarchical_netlists_keep_names_but_collisions_are_rejected(self):
        other = self.root / 'other'
        fixture(other, 'b' * 32, 71, top='OtherMacro')
        entries = []
        originals = {}
        for slot, user, uid, value in [(1, self.user, 'a' * 32, 23), (31, other, 'b' * 32, 71)]:
            gate_netlist(user, uid, value)
            path = user / 'backend/design.v'
            # Both tops are distinct, but synthesis retained a shared internal name.
            path.write_text(path.read_text().replace('XOR8 u_cell', 'fifo u_cell') +
                            '\nmodule fifo(input wire [7:0] A,B, output wire [7:0] Y); XOR8 x(.*); endmodule\n')
            state, prepared = prepare(user)
            netlist(user, state, prepared)
            self.assertIn('module fifo(', (prepared / 'netlist.sv').read_text())
            originals[path] = path.read_bytes()
            entries.append({'slot': slot, 'uid': uid, 'cell': state['cell'],
                            'netlist': path.relative_to(self.root).as_posix(), 'dependencies': ['test-cells']})
        manifest = self.root / 'assembly.json'
        write_json(manifest, {'reference': False, 'macros': entries})
        with self.assertRaisesRegex(MacroError, 'definition collision: fifo'):
            integrate.assembly(self.root, manifest, self.available_libraries())
        for path, original in originals.items():
            self.assertEqual(path.read_bytes(), original)
        path = other / 'backend/design.v'
        path.write_text(path.read_text().replace('fifo', 'OtherFifo'))
        resolved = integrate.assembly(self.root, manifest, self.available_libraries())
        self.assertIn('module OtherFifo(', integrate.assembly_text(resolved[1][1]))


    def test_frame_name_collision_fails_before_replacing_output(self):
        gate_netlist(self.user, 'a' * 32, 23)
        path = self.user / 'backend/design.v'
        path.write_text(path.read_text().replace('MacroTop', 'FrameTop'))
        manifest = self.user / 'assembly.json'
        write_json(manifest, {'reference': False, 'macros': [{
            'slot': 1, 'uid': 'a' * 32, 'cell': 'FrameTop',
            'netlist': 'backend/design.v', 'dependencies': ['test-cells']}]})
        with self.assertRaisesRegex(MacroError, 'definition collision: FrameTop'):
            integrate.assembly(self.root, manifest, self.available_libraries())


    def test_v2_export_remains_importable_without_changing_hardened_top(self):
        from mpc_macro.macro_contract import namespace, owned_name, digest
        from mpc_macro.macro_package import seal
        from mpc_macro.svtools import declarations
        state, output = prepare(self.user)
        directory = self.root / 'legacy'
        unpack(export_rtl(self.user, state, output), directory)
        renames = {name: owned_name(namespace(state), name) for name in state['definitions']}
        rtl = directory / 'rtl/design.sv'
        rtl.write_text(emit(parse_text(rtl.read_text()), renames))
        test = directory / 'tests/smoke.sv'
        test.write_text(emit(parse_text(test.read_text()), renames))
        meta = read_json(directory / 'artifact.json')
        meta.update(format=2, cell=renames['MacroTop'], renames=renames, rtl_sha256=digest(rtl))
        seal(directory, {k: v for k, v in meta.items() if k not in {'files', 'content_sha256'}})
        verify(directory)
        integrate.validate(directory, {})
        package = self.root / 'legacy.tar'
        archive(directory, package)
        identifier = self.resolve_export(self.root, package, {})
        imported = verify(self.root / 'build/macros' / identifier)
        self.assertEqual(imported['cell'], renames['MacroTop'])
        self.assertEqual(imported['format'], 3)
        self.assertEqual(declarations(parse_text(rtl.read_text())).keys(), set(renames.values()))


    def test_artifact_checksums_and_no_symlinks(self):
        path = self.netlist_package()
        directory = self.root / 'unpacked'
        unpack(path, directory)
        rtl = directory / 'rtl/design.sv'
        original = rtl.read_text()
        rtl.write_text(original + '\n// altered\n')
        with self.assertRaisesRegex(MacroError, 'checksum mismatch'):
            verify(directory)
        rtl.unlink()
        rtl.symlink_to(self.user / 'rtl/design.sv')
        with self.assertRaisesRegex(MacroError, 'symlinks'):
            verify(directory)


    def test_malformed_artifact_fields_report_validation_errors(self):
        package = self.netlist_package()
        directory = self.root / 'unpacked'
        original = unpack(package, directory)
        cases = [
            {'describe': []},
            {'renames': {'MacroTop': []}},
            {'tests': [{**original['tests'][0], 'source': []}]},
            {'physical': {}},
            {'format': 1},
        ]
        for change in cases:
            with self.subTest(change=change):
                meta = copy.deepcopy(original)
                meta.update(change)
                meta['content_sha256'] = object_digest({k: v for k, v in meta.items()
                                                       if k != 'content_sha256'})
                write_json(directory / 'artifact.json', meta)
                with self.assertRaises(MacroError):
                    verify(directory)


    def test_assembly_runs_each_configured_artifact_once_and_propagates_failure(self):
        first = export_rtl(self.user, *prepare(self.user))
        other = self.root / 'other'
        fixture(other, 'b' * 32, 71, top='OtherMacro')
        second = export_rtl(other, *prepare(other))
        manifest = self.root / 'assembly.json'
        write_json(manifest, {'reference': False, 'macros': [
            {'slot': slot, 'rtl_export': archive.relative_to(self.root).as_posix()}
            for slot, archive in [(1, first), (2, first), (31, second)]]})
        original = manifest.read_bytes()
        resolved = integrate.assembly(self.root, manifest, {})
        expected = list(dict.fromkeys(entry['artifact'] for entry in resolved[1]))
        with patch.object(integrate, 'verify_tests') as run_tests:
            integrate.verify_assembly_tests(self.root, manifest, {}, 'verilator', 60)
            self.assertEqual([call.args[1] for call in run_tests.call_args_list], expected)
        with patch.object(integrate, 'verify_tests', side_effect=MacroError('simulation failed')):
            with self.assertRaisesRegex(MacroError, 'simulation failed'):
                integrate.verify_assembly_tests(self.root, manifest, {}, 'verilator', 60)
        self.assertEqual(manifest.read_bytes(), original)


    def test_assembly_output_symlink_never_replaces_its_target(self):
        target = self.root / 'build/keep'
        target.mkdir(parents=True)
        marker = target / 'user-file'
        marker.write_text('keep this')
        output = self.root / 'build/assembly'
        output.symlink_to(target, target_is_directory=True)
        manifest = self.root / 'assembly.json'
        write_json(manifest, {'reference': False, 'macros': []})
        with self.assertRaisesRegex(MacroError, 'symlink'):
            integrate.generate(self.root, manifest, output, {})
        self.assertEqual(marker.read_text(), 'keep this')
        self.assertTrue(output.is_symlink())


    def test_assembly_output_cannot_overwrite_store_or_inputs(self):
        package = export_rtl(self.user, *prepare(self.user))
        plan = self.root / 'assembly.json'
        write_json(plan, {'reference': False, 'macros': [{
            'slot': 1, 'rtl_export': package.relative_to(self.root).as_posix()}]})
        identifier = integrate.assembly(self.root, plan, {})[1][0]['artifact']
        store = self.root / 'build/macros'
        original = (store / identifier / 'artifact.json').read_bytes()
        for output in (store, store / identifier, store / 'new-output'):
            with self.assertRaisesRegex(MacroError, 'artifact store'):
                integrate.generate(self.root, plan, output, {})
            self.assertEqual((store / identifier / 'artifact.json').read_bytes(), original)
        output = self.root / 'build/custom'
        output.mkdir()
        marker = output / 'input.v'
        marker.write_text('keep this input')
        with self.assertRaisesRegex(MacroError, 'not owned'):
            integrate.generate(self.root, plan, output, {})
        self.assertEqual(marker.read_text(), 'keep this input')
        # Even a previously generated directory may not contain the input plan.
        marker.unlink()
        integrate.generate(self.root, plan, output, {})
        local_plan = output / 'assembly.json'
        write_json(local_plan, {'reference': False, 'macros': []})
        with self.assertRaisesRegex(MacroError, 'input configuration'):
            integrate.generate(self.root, local_plan, output, {})
        self.assertTrue(local_plan.exists())


    def test_assembly_replacement_preserves_extra_files_and_inputs(self):
        output = self.root / 'build/custom'
        plan = self.root / 'assembly.json'
        write_json(plan, {'reference': False, 'macros': []})
        integrate.generate(self.root, plan, output, {})
        original = (output / 'assembly.lock.json').read_bytes()
        archive = output / 'inbox.tar'
        shutil.copyfile(export_rtl(self.user, *prepare(self.user)), archive)
        before = archive.read_bytes()
        write_json(plan, {'reference': True, 'macros': [
            {'slot': 31, 'rtl_export': 'build/custom/inbox.tar'}]})
        for _ in range(2):
            with self.assertRaisesRegex(MacroError, 'not owned.*inbox.tar'):
                integrate.generate(self.root, plan, output, {})
            self.assertEqual(archive.read_bytes(), before)
            self.assertEqual((output / 'assembly.lock.json').read_bytes(), original)
        archive.unlink()
        write_json(plan, {'reference': True, 'macros': []})
        for name in ('notes.json', 'other.sv', 'pll/verilog/keep.v'):
            marker = output / name
            marker.write_text('keep')
            with self.assertRaisesRegex(MacroError, 'not owned'):
                integrate.generate(self.root, plan, output, {})
            self.assertEqual(marker.read_text(), 'keep')
            marker.unlink()
        # Simulate a file arriving during validation.
        def late_file(*args):
            archive.write_bytes(before)
            return {}
        with self.assertRaisesRegex(MacroError, 'not owned.*inbox.tar'):
            integrate.generate(self.root, plan, output, {}, check_candidate=late_file)
        self.assertEqual(archive.read_bytes(), before)
        self.assertEqual((output / 'assembly.lock.json').read_bytes(), original)
        archive.unlink()
        integrate.generate(self.root, plan, output, {})
        self.assertTrue(read_json(output / 'assembly.lock.json')['reference'])

    def test_assembly_rejects_generated_files_reused_as_netlist_inputs(self):
        output = self.root / 'build/custom'
        plan = self.root / 'assembly.json'
        write_json(plan, {'reference': False, 'macros': []})
        integrate.generate(self.root, plan, output, {})
        generated = 'build/custom/PLL_TOP.sv'
        original = (self.root / generated).read_bytes()
        (self.root / 'wrapper.sv').write_text(f'`include "{generated}"\n')
        for source in (generated, 'wrapper.sv'):
            write_json(plan, {'macros': [{'slot': 1, 'netlist': source,
                                          'cell': 'MacroTop', 'uid': 'a' * 32}]})
            with self.assertRaisesRegex(MacroError, 'active input'):
                integrate.generate(self.root, plan, output, {})
            self.assertEqual((self.root / generated).read_bytes(), original)

    def test_single_plan_defaults_netlist_only_and_failed_generation_preserves_output(self):
        gate_netlist(self.user, 'a' * 32, 23)
        available = self.available_libraries()
        available.defaults = ('test-cells',)
        entry = {'slot': 1, 'uid': 'a' * 32,
                 'cell': cell_name({'uid': 'a' * 32, 'top': 'MacroTop'}),
                 'netlist': 'backend/design.v'}
        manifest = self.user / 'assembly.json'
        write_json(manifest, {'reference': False, 'macros': [entry, {**entry, 'slot': 31}]})
        original = manifest.read_bytes()
        output = self.root / 'build/assembly'
        result, entries, _ = integrate.generate(self.root, manifest, output, available)
        self.assertEqual([item['slot'] for item in result['slots']], [1, 31])
        self.assertEqual(entries[0]['artifact'], entries[1]['artifact'])
        identifier = entries[0]['artifact']
        meta = verify(self.root / 'build/macros' / identifier)
        self.assertEqual(meta['views'], {'netlist': 'netlist/design.v'})
        self.assertEqual(meta['describe'], '')
        self.assertEqual(meta['tests'], [])
        self.assertEqual(meta['dependencies'][0]['name'], 'test-cells')
        self.assertIn('blackbox-', (output / 'synthesis.f').read_text())
        self.assertNotIn('/netlist/design.v', (output / 'synthesis.f').read_text())
        self.assertIn('/netlist/design.v', (output / 'simulation.f').read_text())
        with patch.object(integrate, 'simulate') as sim:
            self.assertFalse(integrate.verify_tests(self.root, identifier, available, 'verilator', 60))
            sim.assert_not_called()
        self.assertEqual(integrate.assembly(self.root, manifest, available)[0], result)
        self.assertEqual(manifest.read_bytes(), original)
        before = (output / 'assembly.lock.json').read_bytes()
        for invalid in ([entry, entry], [{**entry, 'slot': 0}], [{**entry, 'slot': 32}],
                        [{**entry, 'physical': {}}], [{**entry, 'dependencies': ['missing']}],
                        [{**entry, 'cell': 'WrongMacro'}], [{**entry, 'view': 'rtl'}],
                        [{**entry, 'view': []}]):
            write_json(manifest, {'reference': False, 'macros': invalid})
            plan_bytes = manifest.read_bytes()
            with self.assertRaises(MacroError):
                integrate.generate(self.root, manifest, output, available)
            self.assertEqual((output / 'assembly.lock.json').read_bytes(), before)
            self.assertEqual(manifest.read_bytes(), plan_bytes)


    def test_single_plan_export_metadata_and_view_switch(self):
        exported = export_rtl(self.user, *prepare(self.user))
        gate_netlist(self.user, 'a' * 32, 23)
        available = self.available_libraries()
        entry = {'slot': 7, 'rtl_export': exported.relative_to(self.user).as_posix(),
                 'netlist': 'backend/design.v', 'dependencies': ['test-cells']}
        manifest = self.user / 'assembly.json'
        write_json(manifest, {'macros': [entry]})
        result, entries, _ = integrate.assembly(self.root, manifest, available)
        identifier = entries[0]['artifact']
        meta = verify(self.root / 'build/macros' / identifier)
        self.assertEqual(set(meta['views']), {'rtl', 'netlist'})
        self.assertEqual(meta['describe'], 'Fixture 23')
        self.assertEqual([test['name'] for test in meta['tests']], ['smoke'])
        self.assertFalse((self.root / 'build/macros' / identifier / 'source').exists())
        self.assertTrue(result['reference'])
        self.assertEqual(entries[0]['view'], 'netlist')
        write_json(manifest, {'macros': [{**entry, 'view': 'rtl'}]})
        original = manifest.read_bytes()
        _, switched, _ = integrate.assembly(self.root, manifest, available)
        self.assertEqual(switched[0]['view'], 'rtl')
        self.assertEqual(switched[0]['artifact'], identifier)
        self.assertEqual(manifest.read_bytes(), original)
        for macros in ([{**entry, 'uid': 'b' * 32}],
                       [entry, {**entry, 'slot': 8, 'view': 'rtl'}]):
            write_json(manifest, {'macros': macros})
            with self.assertRaises(MacroError):
                integrate.assembly(self.root, manifest, available)


    def test_export_dependency_is_inherited_without_retyping_library_names(self):
        gate_netlist(self.user, 'a' * 32, 23)
        exported = export_rtl(self.user, *prepare(self.user))
        available = self.available_libraries()
        manifest = self.user / 'assembly.json'
        write_json(manifest, {'macros': [{'slot': 1, 'netlist': 'backend/design.v',
                                         'rtl_export': exported.relative_to(self.user).as_posix()}]})
        _, _, used = integrate.assembly(self.root, manifest, available)
        self.assertEqual(set(used), {'test-cells'})
        with self.assertRaisesRegex(MacroError, 'missing or mismatched'):
            integrate.assembly(self.root, manifest, {})


    def test_invalid_library_defaults_fail_without_changing_plan(self):
        config = self.user / 'libraries.json'
        for defaults in (['missing'], ['missing', 'missing'], 'missing', [None]):
            write_json(config, {'libraries': [], 'default_dependencies': defaults})
            with self.assertRaises(MacroError):
                integrate.libraries(self.user, config)


    def test_private_isolation_handles_all_interface_port_forms(self):
        for ports in ('(channel.producer bus, input wire [7:0] a);',
                      '(channel bus, input wire [7:0] a);',
                      '(bus, a); channel bus; input wire [7:0] a;'):
            with self.subTest(ports=ports):
                (self.user / 'rtl/design.sv').write_text('''interface channel;
                  logic [7:0] data; modport producer(output data);
                endinterface
                module fifo''' + ports + '''
                  assign bus.data = a;
                endmodule
                module MacroTop(input wire clock, reset, input wire [108:0] io_in,
                  output wire [108:0] io_out, io_oe);
                  channel bus(); fifo u_fifo(.bus(bus), .a(io_in[7:0]));
                  assign io_out = {101'b0, bus.data}; assign io_oe = 109'hff;
                endmodule''')
                package = export_rtl(self.user, *prepare(self.user))
                plan = self.root / 'interface-assembly.json'
                write_json(plan, {'reference': False, 'macros': [
                    {'slot': 1, 'rtl_export': package.relative_to(self.root).as_posix()}]})
                entry = integrate.assembly(self.root, plan, {})[1][0]
                isolated = integrate.assembly_text(entry)
                interface(isolated, 'MacroTop')
                self.assertNotIn('interface channel;', isolated)
                self.assertNotIn('channel bus', isolated)

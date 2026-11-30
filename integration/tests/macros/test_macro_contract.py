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
from macro import initialize, prepare, export_rtl, netlist
from macro_contract import MacroError, cell_name, load_manifest, object_digest, read_json, write_json
from macro_package import archive, unpack, verify
from svtools import interface, parse_group, parse_text, compile_tree, emit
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

    def test_minimal_template_defaults_preserve_export_and_identity(self):
        project = self.root / 'minimal'
        shutil.copytree(ROOT / 'user-kit', project, ignore=shutil.ignore_patterns('__pycache__', 'build', 'dist', '.venv'))
        initialize(project)
        minimal = read_json(project / 'macro.json')
        self.assertEqual(set(minimal), {'uid', 'describe', 'rtl'})
        original = (project / 'macro.json').read_bytes()
        state, output = prepare(project)
        self.assertEqual(state['cell'], cell_name({**minimal, 'top': 'MacroTop'}))
        first = export_rtl(project, state, output).read_bytes()
        self.assertEqual((project / 'macro.json').read_bytes(), original)
        write_json(project / 'macro.json', load_manifest(project))
        second = export_rtl(project, *prepare(project)).read_bytes()
        self.assertEqual(first, second)
        with self.assertRaisesRegex(MacroError, 'already exists'):
            initialize(project)

    def test_manifest_defaults_do_not_mask_invalid_explicit_values(self):
        original = read_json(self.user / 'macro.json')
        for key, value in [('format', True), ('interface', 'unknown'), ('top', None),
                           ('tests', []), ('tests', None), ('dependencies', None)]:
            with self.subTest(key=key, value=value):
                write_json(self.user / 'macro.json', {**original, key: value})
                with self.assertRaises(MacroError):
                    load_manifest(self.user)

    def test_uid_change_after_prepare_requires_new_export_validation(self):
        state, output = prepare(self.user)
        data = read_json(self.user / 'macro.json')
        write_json(self.user / 'macro.json', {**data, 'uid': 'b' * 32})
        with self.assertRaisesRegex(MacroError, 'changed after prepare'):
            export_rtl(self.user, state, output)
        updated, _ = prepare(self.user)
        self.assertEqual(updated['cell'], state['cell'])
        self.assertEqual(updated['rtl_sha256'], state['rtl_sha256'])

    def test_original_names_headers_macros_and_reproducibility(self):
        state, output = prepare(self.user)
        source = (output / 'design.sv').read_text()
        self.assertEqual(state['cell'], 'MacroTop')
        self.assertEqual(state['definitions'], ['MacroTop', 'common_pkg', 'fifo', 'uart'])
        self.assertIn('wire [7:0] fifo;', source)  # Local signal must not be renamed.
        self.assertIn('common_pkg' + '::VALUE', source)
        self.assertIn('endpackage : ' + 'common_pkg', source)
        self.assertIn('`timescale 10ns / 1ps', source)
        self.assertNotIn('`include', source)
        self.assertNotIn('`VALUE', source)
        original = syntax.SyntaxTree.fromFiles([str(self.user / 'rtl/design.sv')])
        self.assertEqual(source, emit(original, {}))
        first = export_rtl(self.user, state, output).read_bytes()
        second = export_rtl(self.user, *prepare(self.user)).read_bytes()
        self.assertEqual(first, second)
        package = self.root / 'package'
        path = next((self.user / 'dist').glob('*.tar'))
        unpack(path, package)
        self.assertTrue((package / 'source/rtl/config.svh').is_file())
        relocated = self.root / 'moved'
        shutil.copytree(self.user, relocated)
        self.assertEqual(prepare(relocated)[0]['rtl_sha256'], state['rtl_sha256'])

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

    def test_export_rejects_edits_after_preparation_without_overwriting_release(self):
        state, output = prepare(self.user)
        released = export_rtl(self.user, state, output)
        archive_bytes = released.read_bytes()
        for relative, changed in (
                ('rtl/config.svh', "`define VALUE 8'd99\n"),
                ('tests/tb.sv', (self.user / 'tests/tb.sv').read_text().replace('#12;', '#13;'))):
            path = self.user / relative
            original = path.read_bytes()
            path.write_text(changed)
            with self.assertRaisesRegex(MacroError, 'changed after prepare'):
                export_rtl(self.user, state, output)
            self.assertEqual(released.read_bytes(), archive_bytes)
            self.assertEqual(len(list((self.user / 'dist').glob('*.tar'))), 1)
            path.write_bytes(original)

    def test_export_rejects_changed_dependency_model(self):
        gate_netlist(self.user, 'a' * 32, 23)
        state, output = prepare(self.user)
        model = self.user / 'models/cells.v'
        model.write_text(model.read_text().replace('A^B', 'A&B'))
        with self.assertRaisesRegex(MacroError, 'changed after prepare'):
            export_rtl(self.user, state, output)
        self.assertFalse((self.user / 'dist').exists())

    def test_export_rejects_source_edit_during_snapshot_copy(self):
        state, prepared = prepare(self.user)
        package = export_rtl(self.user, state, prepared)
        original_archive = package.read_bytes()
        original_copy = shutil.copy2

        def edit_during_copy(source, destination, *args, **kwargs):
            if Path(destination).name == 'config.svh':
                Path(source).write_text("`define VALUE 8'd99\n")
            return original_copy(source, destination, *args, **kwargs)

        with patch('macro.shutil.copy2', side_effect=edit_during_copy):
            with self.assertRaisesRegex(MacroError, 'snapshot changed during export'):
                export_rtl(self.user, state, prepared)
        self.assertEqual(package.read_bytes(), original_archive)
        self.assertEqual(len(list((self.user / 'dist').glob('*.tar'))), 1)

    def test_existing_corrupt_export_does_not_replace_its_archive(self):
        state, prepared = prepare(self.user)
        package = export_rtl(self.user, state, prepared)
        source = package.with_suffix('') / 'rtl/design.sv'
        source.write_text(source.read_text() + '\n// unexpected edit\n')
        original = package.read_bytes()
        with patch('macro.archive', wraps=archive) as write_archive:
            with self.assertRaisesRegex(MacroError, 'checksum mismatch'):
                export_rtl(self.user, state, prepared)
            write_archive.assert_not_called()
        self.assertEqual(package.read_bytes(), original)

    def test_duplicate_source_and_library_definitions_fail_before_renaming(self):
        config = read_json(self.user / 'macro.json')
        (self.user / 'cells.v').write_text('module fifo(input [7:0] a, output [7:0] y); assign y=~a; endmodule')
        config['dependencies'] = [{'name': 'external', 'sources': ['cells.v']}]
        write_json(self.user / 'macro.json', config)
        with self.assertRaisesRegex(MacroError, 'duplicate definition'):
            prepare(self.user)

    def test_duplicate_definitions_between_libraries_fail_even_when_unused(self):
        config = read_json(self.user / 'macro.json')
        for name in ('one', 'two'):
            (self.user / f'{name}.v').write_text('module unused_cell; endmodule')
        config['dependencies'] = [{'name': name, 'sources': [f'{name}.v']} for name in ('one', 'two')]
        write_json(self.user / 'macro.json', config)
        with self.assertRaisesRegex(MacroError, 'duplicate definition'):
            prepare(self.user)

    def test_exported_snapshot_preserves_unused_include_directories(self):
        (self.user / 'rtl/unused').mkdir()
        manifest = read_json(self.user / 'macro.json')
        manifest['rtl']['include_dirs'] = ['rtl/unused']
        write_json(self.user / 'macro.json', manifest)
        state, output = prepare(self.user)
        exported = export_rtl(self.user, state, output)
        unpack(exported, self.root / 'unpacked')
        snapshot = self.root / 'unpacked/source'
        self.assertTrue((snapshot / 'rtl/unused').is_dir())
        self.assertEqual(prepare(snapshot)[0]['rtl_sha256'], state['rtl_sha256'])

    def test_two_users_same_top_rejected_internal_rtl_isolated_privately(self):
        other = self.root / 'other'
        fixture(other, 'b' * 32, 71)
        first = export_rtl(self.user, *prepare(self.user))
        second = export_rtl(other, *prepare(other))
        manifest = self.root / 'assembly.json'
        def plan(second):
            write_json(manifest, {'reference': False, 'macros': [
                {'slot': slot, 'rtl_export': path.relative_to(self.root).as_posix()}
                for slot, path in [(1, first), (127, second)]]})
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

    def test_unicode_comments_and_literals_preserve_token_offsets(self):
        source = self.user / 'rtl/design.sv'
        source.write_text('// 用户设计：输入与输出\n' + source.read_text().replace(
            'wire [7:0] fifo;', 'initial $display("宏仿真开始");\n  wire [7:0] fifo;'))
        tb = self.user / 'tests/tb.sv'
        tb.write_text('// 边界测试\n' + tb.read_text())
        state, output = prepare(self.user)
        design = (output / 'design.sv').read_text()
        test = (output / 'test-smoke.sv').read_text()
        self.assertIn('// 用户设计：输入与输出', design)
        self.assertIn('"宏仿真开始"', design)
        self.assertIn('// 边界测试', test)
        compile_tree(parse_text(design + test), 'MacroTb')
        self.assertIn(state['cell'] + ' dut', test)

    def test_duplicate_definition_and_global_typedef_rejected(self):
        source = self.user / 'rtl/design.sv'
        original = source.read_text()
        for suffix in ('\nmodule fifo; endmodule', '\ntypedef logic unit_type;', '\nimport common_pkg::*;'):
            source.write_text(original + suffix)
            with self.assertRaises(MacroError):
                prepare(self.user)

    def test_interface_rejects_width_order_and_extra_power_pins(self):
        source = self.user / 'rtl/design.sv'
        original = source.read_text()
        for old, new in (('[65:0] io_in', '[64:0] io_in'),
                         ('[65:0] io_in', '[0:65] io_in'),
                         ('input wire clock, reset', 'input wire [0:0] clock, input wire reset'),
                         ('input wire clock, reset', 'input wire [2:2] clock, input wire reset'),
                         ('input wire clock, reset', 'input wire VDD, clock, reset')):
            source.write_text(original.replace(old, new))
            with self.assertRaises(MacroError):
                prepare(self.user)

    def test_boundary_rejects_overridable_value_and_type_parameters(self):
        ports = ('input wire clock, reset, input wire [65:0] io_in, '
                 'output wire [65:0] io_out, io_oe')
        for header, body in (('#(parameter MODE=1)', ''), ('', 'parameter MODE=1;'),
                             ('#(parameter type T=logic)', ''), ('', 'parameter type T=logic;')):
            with self.subTest(header=header, body=body):
                text = f'module MacroTop {header} ({ports}); {body} endmodule'
                with self.assertRaisesRegex(MacroError, 'boundary parameters'):
                    interface(text, 'MacroTop')
        for header, body in (('#(localparam WIDTH=66)', ''),
                             ('', 'localparam WIDTH=66; localparam type T=logic;')):
            interface(f'module MacroTop {header} ({ports}); {body} endmodule', 'MacroTop')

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

    def test_external_include_escape_rejected(self):
        (self.root / 'outside.svh').write_text('`define EXTERNAL 1\n')
        (self.user / 'rtl/design.sv').write_text('`include "../../outside.svh"\nmodule MacroTop; endmodule\n')
        with self.assertRaisesRegex(MacroError, 'escapes'):
            prepare(self.user)

    def test_mismatched_netlist_top_rejected_without_rewrite(self):
        self.netlist_package()
        path = self.user / 'backend/design.v'
        original = path.read_text().replace(cell_name({'uid': 'a'*32, 'top': 'MacroTop'}), 'WrongMacro')
        path.write_text(original)
        with self.assertRaisesRegex(MacroError, 'declared macro cell'):
            netlist(self.user, *prepare(self.user))
        self.assertEqual(path.read_text(), original)

    def test_optional_netlist_check_requires_a_netlist(self):
        with self.assertRaisesRegex(MacroError, 'requires netlist.sources'):
            netlist(self.user, *prepare(self.user))

    def test_hierarchical_netlists_keep_names_but_collisions_are_rejected(self):
        other = self.root / 'other'
        fixture(other, 'b' * 32, 71, top='OtherMacro')
        entries = []
        originals = {}
        for slot, user, uid, value in [(1, self.user, 'a' * 32, 23), (127, other, 'b' * 32, 71)]:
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
        from macro_contract import namespace, owned_name, digest
        from macro_package import seal
        from svtools import declarations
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

    def test_nested_artifact_filename_is_included_in_checksums(self):
        shutil.copy2(self.user / 'rtl/config.svh', self.user / 'rtl/artifact.json')
        source = self.user / 'rtl/design.sv'
        source.write_text(source.read_text().replace('config.svh', 'artifact.json'))
        package = export_rtl(self.user, *prepare(self.user))
        meta = unpack(package, self.root / 'unpacked')
        self.assertIn('source/rtl/artifact.json', meta['files'])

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

    def test_archive_traversal_and_duplicate_entries_rejected(self):
        for index, names in enumerate((['../escape'], ['same', 'same'], ['/absolute'],
                                       ['a/file', 'a//file'], ['same', './same'])):
            path = self.root / f'bad-{index}.tar'
            with tarfile.open(path, 'w') as tar:
                for name in names:
                    member = tarfile.TarInfo(name)
                    member.size = 1
                    tar.addfile(member, io.BytesIO(b'x'))
            with self.assertRaisesRegex(MacroError, 'invalid archive entry'):
                unpack(path, self.root / f'bad-{index}')

    def test_assembly_runs_each_configured_artifact_once_and_propagates_failure(self):
        first = export_rtl(self.user, *prepare(self.user))
        other = self.root / 'other'
        fixture(other, 'b' * 32, 71, top='OtherMacro')
        second = export_rtl(other, *prepare(other))
        manifest = self.root / 'assembly.json'
        write_json(manifest, {'reference': False, 'macros': [
            {'slot': slot, 'rtl_export': archive.relative_to(self.root).as_posix()}
            for slot, archive in [(1, first), (2, first), (127, second)]]})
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

    def test_single_plan_defaults_netlist_only_and_failed_generation_preserves_output(self):
        gate_netlist(self.user, 'a' * 32, 23)
        available = self.available_libraries()
        available.defaults = ('test-cells',)
        entry = {'slot': 1, 'uid': 'a' * 32,
                 'cell': cell_name({'uid': 'a' * 32, 'top': 'MacroTop'}),
                 'netlist': 'backend/design.v'}
        manifest = self.user / 'assembly.json'
        write_json(manifest, {'reference': False, 'macros': [entry, {**entry, 'slot': 127}]})
        original = manifest.read_bytes()
        output = self.root / 'build/assembly'
        result, entries, _ = integrate.generate(self.root, manifest, output, available)
        self.assertEqual([item['slot'] for item in result['slots']], [1, 127])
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
        for invalid in ([entry, entry], [{**entry, 'slot': 0}], [{**entry, 'slot': 128}],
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

    def test_testbench_timescale_preserved(self):
        source = self.user / 'tests/time.sv'
        source.write_text('`timescale 100ns/10ps\nmodule TimeTb; initial #2 $finish; endmodule\n')
        text = emit(parse_group(self.user, {'sources': ['tests/time.sv']}), {})
        self.assertIn('`timescale 100ns / 10ps', text)

    def test_export_is_rtl_only_and_rejects_physical_configuration(self):
        gate_netlist(self.user, 'a' * 32, 23)
        manifest = read_json(self.user / 'macro.json')
        manifest['physical'] = {'gds': ['missing.gds']}
        write_json(self.user / 'macro.json', manifest)
        with self.assertRaisesRegex(MacroError, 'unknown fields'):
            prepare(self.user)
        del manifest['physical']
        write_json(self.user / 'macro.json', manifest)
        package = export_rtl(self.user, *prepare(self.user))
        directory = self.root / 'export'
        metadata = unpack(package, directory)
        self.assertEqual(metadata['kind'], 'rtl-export')
        self.assertEqual(set(metadata['views']), {'rtl'})
        self.assertNotIn('physical', metadata)
        self.assertFalse((directory / 'source/backend').exists())
        self.assertIsNone(read_json(directory / 'source/macro.json')['netlist'])
        self.assertEqual((directory / 'rtl.f').read_text(), 'rtl/design.sv\n')
        self.assertTrue(package.with_suffix('').is_dir())

    def test_package_time_literal_semantics_preserved(self):
        original = '`timescale 100ns/10ps\npackage p; parameter time T=100ns; endpackage\nmodule top;endmodule'
        before = compile_tree(parse_text(original), 'top').getPackage('p').find('T').value
        after = emit(parse_text(original), {'p': 'prefixed_p'})
        actual = compile_tree(parse_text(after), 'top').getPackage('prefixed_p').find('T').value
        self.assertEqual(str(before), str(actual))

    def test_internal_interfaces_keep_source_names(self):
        source = self.user / 'rtl/design.sv'
        source.write_text('''interface channel;
          logic [7:0] data; modport producer(output data);
        endinterface
        module fifo(channel.producer bus, input wire [7:0] a);
          assign bus.data = a;
        endmodule
        module MacroTop(input wire clock, reset, input wire [65:0] io_in,
          output wire [65:0] io_out, io_oe);
          channel bus(); fifo u_fifo(.bus(bus), .a(io_in[7:0]));
          assign io_out = {58'b0, bus.data}; assign io_oe = 66'hff;
        endmodule
        ''')
        state, output = prepare(self.user)
        self.assertIn('channel', state['definitions'])
        interface((output / 'design.sv').read_text(), state['cell'])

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
                module MacroTop(input wire clock, reset, input wire [65:0] io_in,
                  output wire [65:0] io_out, io_oe);
                  channel bus(); fifo u_fifo(.bus(bus), .a(io_in[7:0]));
                  assign io_out = {58'b0, bus.data}; assign io_oe = 66'hff;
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

    def test_private_isolation_rejects_ambiguous_type_parameter_shadow(self):
        source = '''interface channel; logic data; endinterface
        module helper #(parameter type channel = logic) (input channel a); endmodule
        module Top; helper u(1'b0); endmodule'''
        compile_tree(parse_text(source), 'Top')
        with self.assertRaisesRegex(MacroError, 'local type shadows'):
            emit(parse_text(source), {'channel': 'private_channel', 'helper': 'private_helper'})


if __name__ == '__main__':
    unittest.main()

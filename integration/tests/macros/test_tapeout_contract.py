import tempfile
import unittest
import hashlib
import shutil
from pathlib import Path

from fixtures import ROOT
from mpc_macro.macro_contract import MacroError, load_manifest, read_json, write_json
from mpc_macro.svtools import declarations, emit, library_texts, parse_text
from fixtures import fixture
from mpc_macro.macro import export_rtl, prepare
from export_tapeout import export
from integrate import libraries


UDP = '''primitive shared_udp (q, d);
output q; input d;
table
0 : 0;
1 : 1;
endtable
endprimitive
'''


class ExternalPrimitivesTest(unittest.TestCase):
    def test_functional_library_handles_vendor_timing_without_mutating_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            # Keywords in comments/strings and UTF-8 must not alter the ranges
            # removed from the actual specify syntax nodes.
            source = '''// 中文注释 specify endspecify
`timescale 10ns/1ps
module vendor_cell(input wire a, output wire y);
  localparam string note = "specify endspecify";
  assign y = a;
  specify
    ifnone (posedge a => (y+:1'b1)) = 0;
  endspecify
endmodule
'''
            path = root / 'cells.v'
            path.write_text(source)
            dependency = {'name': 'vendor', 'sources': ['cells.v']}
            with self.assertRaisesRegex(MacroError, 'ifnone'):
                library_texts(root, [dependency])
            text = library_texts(root, [{**dependency, 'functional': True}])[0][1]
            self.assertIn('assign y = a;', text)
            self.assertIn('"specify endspecify"', text)
            self.assertIn('10ns / 1ps', text)
            self.assertNotIn('ifnone', text)
            self.assertEqual(path.read_text(), source)
            parse_text(text)
            path.write_text(source.replace('assign y = a;', 'assign y = ;'))
            with self.assertRaises(MacroError):
                library_texts(root, [{**dependency, 'functional': True}])

    def test_functional_option_is_explicit_boolean_for_user_dependencies(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            fixture(root, 'e' * 32, 9)
            (root / 'cells.v').write_text('module vendor_cell; endmodule')
            config = read_json(root / 'macro.json')
            config['dependencies'] = [{'name': 'vendor', 'sources': ['cells.v'], 'functional': True}]
            write_json(root / 'macro.json', config)
            self.assertTrue(load_manifest(root)['dependencies'][0]['functional'])
            config['dependencies'][0]['functional'] = 'true'
            write_json(root / 'macro.json', config)
            with self.assertRaisesRegex(MacroError, 'boolean'):
                load_manifest(root)

    def test_shared_primitives_merge_but_conflicts_fail(self):
        combined = emit(parse_text(UDP + '// second threshold library\n' + UDP), {}, allow_udp=True)
        self.assertEqual(combined.count('primitive shared_udp'), 1)
        self.assertEqual(set(declarations(parse_text(combined), allow_udp=True)), {'shared_udp'})
        with self.assertRaisesRegex(MacroError, 'conflicting external primitive'):
            emit(parse_text(UDP + UDP.replace('1 : 1;', '1 : 0;')), {}, allow_udp=True)

    def test_udp_support_does_not_relax_user_rtl_contract(self):
        with self.assertRaisesRegex(MacroError, 'unsupported'):
            declarations(parse_text(UDP))
        with self.assertRaisesRegex(MacroError, 'duplicate'):
            emit(parse_text('module vendor_cell; endmodule\nmodule vendor_cell; endmodule'), {}, allow_udp=True)

    def test_existing_handoff_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            output = root / 'dist/handoff'
            output.mkdir(parents=True)
            marker = output / 'do-not-overwrite'
            marker.write_text('existing handoff')
            with self.assertRaisesRegex(MacroError, 'already exists'):
                export(root, root / 'assembly.json', output, {})
            self.assertEqual(marker.read_text(), 'existing handoff')


class TechnologyProvenanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.available = libraries(ROOT, ROOT / 'integration/libraries.json')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'integration/technology', self.root / 'integration/technology')
        self.manifest = self.root / 'assembly.json'
        write_json(self.manifest, {'reference': False, 'macros': []})
        self.output = self.root / 'build/handoff'

    def test_library_label_cannot_substitute_different_implementation(self):
        text = 'module CKGTX1_9TLVT(input CK,E,TE,output Q); assign Q=CK; endmodule\n'
        available = {'ics55-9t': (hashlib.sha256(text.encode()).hexdigest(), text)}
        with self.assertRaisesRegex(MacroError, 'differs from the recorded'):
            export(self.root, self.manifest, self.output, available)
        self.assertFalse(self.output.exists())

    def test_export_separates_functional_views_from_original_models(self):
        shutil.copytree(ROOT / 'integration/rtl', self.root / 'integration/rtl')
        output = export(self.root, self.manifest, self.output, self.available)
        provenance = read_json(output / 'provenance.json')
        lock = read_json(output / 'tapeout.lock.json')
        models = {line for line in (output / 'simulation.f').read_text().splitlines()
                  if line.startswith('models/')}
        self.assertEqual(models, {'models/IC055L_GPIO3P3V_CDG.v', 'models/ics55-9t.sv'})
        self.assertNotIn('models/', (output / 'synthesis.f').read_text())
        self.assertEqual(lock['libraries']['ics55-9t'], lock['files']['models/ics55-9t.sv'])
        self.assertEqual((output / 'models/LICENSE').read_bytes(),
                         (self.root / 'integration/technology/cx55/models/LICENSE').read_bytes())
        for name, entry in provenance['files'].items():
            model = name if name in models else 'models/original/' + Path(name).name
            self.assertEqual(hashlib.sha256((output / model).read_bytes()).hexdigest(), entry['sha256'])

    def test_handoff_uses_isolated_internal_rtl_and_original_tops(self):
        from mpc_macro.svtools import interface
        shutil.copytree(ROOT / 'integration/rtl', self.root / 'integration/rtl')
        entries, snapshots = [], {}
        for slot, uid, value, top in [(1, 'a' * 32, 23, 'UartMacro'),
                                     (127, 'b' * 32, 71, 'VectorMacro')]:
            user = self.root / f'user-{slot}'
            fixture(user, uid, value, top=top)
            package = export_rtl(user, *prepare(user))
            snapshots[package] = package.read_bytes()
            entries.append({'slot': slot, 'rtl_export': package.relative_to(self.root).as_posix()})
        write_json(self.manifest, {'reference': False, 'macros': entries})
        output = export(self.root, self.manifest, self.output, self.available)
        texts = [path.read_text() for path in (output / 'macros').glob('*/rtl/design.sv')]
        self.assertEqual(len(texts), 2)
        combined = ''.join(texts)
        interface(combined, 'UartMacro')
        interface(combined, 'VectorMacro')
        self.assertNotIn('module fifo(', combined)
        self.assertNotIn('package common_pkg;', combined)
        for package, original in snapshots.items():
            self.assertEqual(package.read_bytes(), original)
        for line in (output / 'synthesis.f').read_text().splitlines():
            if line.startswith('macros/'):
                self.assertIn(line, (output / 'simulation.f').read_text())

    def test_handoff_checks_real_reference_and_io_definition_collisions(self):
        for name in ('integration/rtl', 'integration/reference/hw',
                     'integration/reference/config', 'integration/reference/scripts'):
            shutil.copytree(ROOT / name, self.root / name)
        user = self.root / 'user'
        fixture(user, 'a' * 32, 23)
        path = user / 'rtl/design.sv'
        template = path.read_text()
        for top in ('uart_regs', 'PDBSDU'):
            path.write_text(template.replace('MacroTop', top))
            config = read_json(user / 'macro.json')
            write_json(user / 'macro.json', {**config, 'top': top})
            tb = user / 'tests/tb.sv'
            tb.write_text(tb.read_text().replace('MacroTop dut', top + ' dut').replace('uart_regs dut', top + ' dut'))
            package = export_rtl(user, *prepare(user))
            write_json(self.manifest, {'reference': True, 'macros': [{
                'slot': 1, 'rtl_export': package.relative_to(self.root).as_posix()}]})
            with self.assertRaisesRegex(MacroError, 'handoff definition collision'):
                export(self.root, self.manifest, self.output, self.available)
            self.assertFalse(self.output.exists())

    def test_io_and_standard_cell_models_both_require_matching_hashes(self):
        for filename in ('IC055L_GPIO3P3V_CDG.v', 'ICsprout55_9THVT_basic.v'):
            with self.subTest(filename=filename):
                model = self.root / 'integration/technology/cx55/models' / filename
                original = model.read_bytes()
                model.write_bytes(original + b'\n// edited model\n')
                with self.assertRaisesRegex(MacroError, 'model hash/version mismatch'):
                    export(self.root, self.manifest, self.output, self.available)
                self.assertFalse(self.output.exists())
                model.write_bytes(original)

"""Submission intake checks run without generating a combined design."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fixtures import fixture
import integrate
from mpc_macro.macro import export_rtl, prepare
from mpc_macro.macro_contract import MacroError, write_json


class PreflightTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = self.root / 'assembly.json'
        self.netlist = {'slot': 4, 'cell': 'MacroTop', 'uid': 'c' * 32, 'netlist': 'design.v'}
        (self.root / 'design.v').write_text(
            "module MacroTop(input wire clock, reset, input wire [108:0] io_in, "
            "output wire [108:0] io_out, io_oe); assign io_out='0; assign io_oe='0; endmodule\n")

    def submission(self, slot, uid):
        user = self.root / f'user-{slot}'
        fixture(user, uid, slot)
        path = export_rtl(user, *prepare(user))
        return {'slot': slot, 'rtl_export': path.relative_to(self.root).as_posix()}

    def inspect(self, entries, expected):
        write_json(self.plan, {'macros': entries})
        original = self.plan.read_bytes()
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(integrate.preflight(self.plan, {}), expected)
        self.assertEqual(self.plan.read_bytes(), original)
        self.assertFalse((self.root / 'build').exists())
        return output.getvalue()

    def test_independent_submissions_keep_the_same_top(self):
        report = self.inspect([self.submission(1, 'a' * 32), self.submission(2, 'b' * 32),
                               self.netlist], True)
        self.assertEqual(report.count('MacroTop'), 3)
        self.assertIn('STRUCTURAL CHECK ONLY', report)
        self.assertIn('passed=2, warnings=1, failed=0', report)

    def test_collects_errors_across_slots_and_preserves_valid_rows(self):
        report = self.inspect([self.netlist, {**self.netlist, 'slot': 2, 'view': 'rtl'},
                               {**self.netlist, 'slot': 3, 'netlist': 'missing.v'},
                               {**self.netlist, 'slot': 4}, {'slot': False},
                               self.submission(7, 'a' * 32)], False)
        self.assertEqual(report.count('duplicate slot'), 2)
        self.assertIn('requested rtl view is absent', report)
        self.assertIn('missing.v', report)
        self.assertIn('1..31', report)
        self.assertIn('passed=1, warnings=0, failed=5', report)

    def test_recheck_memory_dependencies_in_archives_and_netlists(self):
        entries = []
        for slot, name in enumerate(('rtl/design.sv', 'tests/tb.sv'), 1):
            user = self.root / f'user-{slot}'
            fixture(user, str(slot) * 32, slot)
            source = user / name
            source.write_text(source.read_text() + 'module Init; reg mem [0:1]; '
                              'initial $readmemh("table.hex", mem); endmodule\n')
            # Model a structurally intact archive from an unchecked producer.
            with patch('mpc_macro.svtools.check_source_tasks'):
                path = export_rtl(user, *prepare(user))
            entries.append({'slot': slot, 'rtl_export': path.relative_to(self.root).as_posix()})
        path = self.root / 'design.v'
        path.write_text(path.read_text().replace('endmodule', 'reg mem [0:1]; '
                                                  'initial $readmemb("bits", mem); endmodule'))
        report = self.inspect([*entries, self.netlist], False)
        self.assertEqual(report.count('external memory data'), 3, report)

    def test_repeated_artifact_and_mixed_revisions(self):
        one = self.submission(1, 'a' * 32)
        self.inspect([one, {**one, 'slot': 31}], True)
        report = self.inspect([one, self.submission(2, 'a' * 32)], False)
        self.assertEqual(report.count('mixed revisions or views'), 2)

    def test_incompatible_installed_tools_fail_before_loading_models(self):
        with patch.object(integrate, 'INTERFACE', 'mpc73-v1'):
            with self.assertRaisesRegex(MacroError, 'mpc73-v1.*mpc109-v1.*make setup'):
                integrate.libraries(self.root, self.plan)

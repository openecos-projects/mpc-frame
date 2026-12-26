import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from fixtures import ROOT
from check_source_tree import check_index


class SourceTreeTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.git('init', '-q')
        shutil.copy2(ROOT / '.gitignore', self.root / '.gitignore')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args])

    def file(self, name, text='test input\n'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def test_ignored_outputs_do_not_pollute_source_commit(self):
        for name in ('build/run.v', 'dist/kit/README.md', 'integration/reference/build/fw.elf',
                     'integration/incoming/macro.json', 'scripts/__pycache__/tool.pyc',
                     'scripts/node_modules/package.json'):
            self.file(name)
        for name in ('integration/config.example.json', 'scripts/new_tool.py',
                     'integration/reference/sw/bootrom/hello/retrosoc_fw.bin',
                     'integration/reference/sw/bootrom/uart_poll/uart_poll.bin'):
            self.file(name)
        (self.root / '.tools').symlink_to('/external/toolchain')
        (self.root / '.venv').symlink_to('/external/venv')
        self.git('add', '-A')
        count, errors = check_index(self.root)
        self.assertEqual(errors, [])
        self.assertEqual(count, 5)

    def test_forced_and_misplaced_outputs_are_rejected(self):
        names = ('build/result.v', 'integration/tests/build/test.cpp',
                 'integration/incoming/user.v', 'integration/incoming/macro.json',
                 'scripts/node_modules/runtime.js', '.venv/bin/python',
                 'integration/rtl/soc_pkg.sv', 'integration/tests/wave.vcd',
                 'scripts/experiment.rpt', 'integration/reference/sw/new.bin',
                 'integration/rtl/ics55_ecos_rom_256x32_m8_b1_core.v',
                 'integration/rtl/ics55_ecos_rom_256x32_m8_b1.bitmap',
                 'integration/management/other.romcode', 'integration/management/generation.json',
                 'integration/docs/cn/review-qa.md')
        for name in names:
            self.file(name)
        self.git('add', '-f', '--', *names)
        # Removing an output from disk must not conceal the already staged blob.
        (self.root / 'build/result.v').unlink()
        _, errors = check_index(self.root)
        for name in names:
            self.assertTrue(any(error.startswith(name + ':') for error in errors), name)

    def test_new_ignore_rules_and_external_symlinks_are_enforced(self):
        self.file('.gitignore', 'local-only.txt\n')
        self.file('local-only.txt')
        (self.root / 'tool').symlink_to('/external/tool')
        self.git('add', '-f', '.gitignore', 'local-only.txt', 'tool')
        _, errors = check_index(self.root)
        self.assertTrue(any('local-only.txt: tracked despite' in error for error in errors))
        self.assertTrue(any('tool: source must be a regular file' in error for error in errors))

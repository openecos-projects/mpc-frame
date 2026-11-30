import tempfile
import unittest
from pathlib import Path

from fixtures import ROOT
from clean import clean_generated
from clean_workspace import clean_workspace


class CleanupTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'project'
        self.root.mkdir()

    def file(self, name, content='keep'):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        return path

    def test_private_cleanup_keeps_releases_inputs_and_toolchains(self):
        keep = [self.file(name) for name in (
            'dist/tapeout/tapeout.lock.json', 'dist/user-kit/Makefile',
            'integration/assembly.json', 'integration/incoming/macro.v',
            'integration/incoming/__pycache__/supplied-data',
            'integration/exports/rtl.tar', 'user-kit/macro.json', 'user-kit/dist/rtl.tar',
            'integration/reference/sw/bootrom/hello/retrosoc_fw.bin',
            '.venv/installed', '.tools/verilator', 'scripts/docs-site/node_modules/package.json')]
        remove = [self.file(name) for name in (
            'build/macros/id/artifact.json', 'build/test/obj/sim',
            'integration/reference/build/generated/soc_pkg.sv', 'user-kit/build/prepared/design.sv',
            'scripts/__pycache__/one.pyc', 'user-kit/scripts/__pycache__/two.pyc')]
        clean_workspace(self.root, dry_run=True)
        self.assertTrue(all(path.exists() for path in keep + remove))
        clean_workspace(self.root)
        self.assertTrue(all(path.exists() for path in keep))
        self.assertFalse(any(path.exists() for path in remove))
        self.assertEqual(clean_workspace(self.root), [])

    def test_symlinked_build_is_unlinked_without_following_it(self):
        external = self.root.parent / 'external'
        external.mkdir()
        marker = external / 'important'
        marker.write_text('keep')
        (self.root / 'build').symlink_to(external, target_is_directory=True)
        clean_workspace(self.root)
        self.assertEqual(marker.read_text(), 'keep')
        self.assertFalse((self.root / 'build').is_symlink())

    def test_parent_symlink_rejects_cleanup_before_any_deletion(self):
        marker = self.file('build/keep-until-validation')
        external = self.root.parent / 'external'
        (external / 'reference/build').mkdir(parents=True)
        (self.root / 'integration').symlink_to(external, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink'):
            clean_workspace(self.root)
        self.assertTrue(marker.exists())
        self.assertTrue((external / 'reference/build').is_dir())

    def test_legacy_handoff_requires_relocation_before_cleanup(self):
        keep = self.file('build/tapeout-rev1/tapeout.lock.json')
        cache = self.file('build/cache/data')
        with self.assertRaisesRegex(ValueError, 'move the existing handoff'):
            clean_workspace(self.root)
        self.assertTrue(keep.exists())
        self.assertTrue(cache.exists())

    def test_public_cleanup_preserves_design_and_export(self):
        keep = [self.file(name) for name in ('macro.json', 'rtl/MacroTop.sv', 'dist/revision.tar')]
        cache = self.file('scripts/__pycache__/macro.pyc')
        self.file('build/prepared/design.sv')
        clean_generated(self.root, ('build',), ('scripts', 'tests'))
        self.assertTrue(all(path.exists() for path in keep))
        self.assertFalse(cache.exists())
        self.assertFalse((self.root / 'build').exists())

    def test_unsafe_explicit_paths_are_rejected(self):
        for name in ('..', '.', '/tmp'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                clean_generated(self.root, (name,), ())

import fcntl
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from fixtures import ROOT
from export_user_kit import export_user_kit
from prepare_docs_site import copy_published_docs, prepare_docs_site


class PublicExportTest(unittest.TestCase):
    def setUp(self):
        (ROOT / 'build').mkdir(exist_ok=True)
        self.directory = Path(tempfile.mkdtemp(prefix='export-test-', dir=ROOT / 'build'))
        self.addCleanup(shutil.rmtree, self.directory)
        self.output = self.directory / 'kit'

    def test_exact_public_allowlist_and_clean_reexport(self):
        config = json.loads((ROOT / 'scripts/config/user-kit.json').read_text())
        export_user_kit(ROOT, self.output)
        expected = set(config['files']) | {
            f'docs/{locale}/{page}' for locale in ('cn', 'en') for page in config['pages']}
        if (ROOT / 'LICENSE').exists():
            expected.add('LICENSE')
        actual = {p.relative_to(self.output).as_posix() for p in self.output.rglob('*') if p.is_file()}
        self.assertEqual(actual, expected)
        (self.output / 'macro.json').write_text('private user state')
        (self.output / 'build').mkdir()
        (self.output / 'build/private.txt').write_text('not for release')
        export_user_kit(ROOT, self.output)
        self.assertFalse((self.output / 'macro.json').exists())
        self.assertFalse((self.output / 'build').exists())
        for name in ('FrameTop.sv', 'integration', 'dev', 'Makefile.dev', '.git'):
            self.assertFalse((self.output / name).exists())
        self.assertNotIn('FrameTop', (self.output / 'scripts/macro.py').read_text())

    def test_public_docs_and_theme_have_no_private_pages(self):
        pages = set(json.loads((ROOT / 'scripts/config/user-kit.json').read_text())['pages'])
        site = self.directory / 'site'
        copy_published_docs(ROOT, site)
        actual = {p.relative_to(site).as_posix() for p in site.rglob('*.md')}
        self.assertEqual(actual, pages | {f'en/{page}' for page in pages})
        for private in ('integration.md', 'design-control.md', 'io-map.md', 'reference-design.md'):
            self.assertNotIn(private, pages)
        theme = ROOT / 'scripts/docs-site/.vitepress/theme'
        self.assertFalse((theme / 'components/FrameArchitecture.vue').exists())

    def test_invalid_export_preserves_previous_output(self):
        export_user_kit(ROOT, self.output)
        original = (self.output / 'Makefile').read_bytes()
        bad = self.directory / 'bad.json'
        bad.write_text(json.dumps({'files': ['missing-file'], 'pages': []}))
        with self.assertRaises(ValueError):
            export_user_kit(ROOT, self.output, bad)
        self.assertEqual((self.output / 'Makefile').read_bytes(), original)
        with self.assertRaises(ValueError):
            export_user_kit(ROOT, ROOT / 'user-kit')

    def test_output_symlink_never_replaces_its_target(self):
        from export_tapeout import export
        target = self.directory / 'keep'
        target.mkdir()
        marker = target / 'user-file'
        marker.write_text('keep this')
        self.output.symlink_to(target, target_is_directory=True)
        for operation in (
                lambda: export_user_kit(ROOT, self.output),
                lambda: prepare_docs_site(ROOT, self.output),
                lambda: export(ROOT, ROOT / 'integration/assembly.json', self.output, {})):
            with self.assertRaisesRegex(ValueError, 'symlink'):
                operation()
            self.assertEqual(marker.read_text(), 'keep this')
            self.assertTrue(self.output.is_symlink())

    def test_docs_prepare_keeps_existing_site_on_failure_and_replaces_cleanly(self):
        root = self.directory / 'docs-workspace'
        site = root / 'scripts/docs-site'
        for relative in ('.vitepress', 'public', 'node_modules'):
            (site / relative).mkdir(parents=True)
        (site / '.vitepress/config.mts').write_text('export default {}')
        output = root / 'build/docs-site'
        (output / '.vitepress').mkdir(parents=True)
        (output / '.vitepress/config.mts').write_text('export default {}')
        old = output / 'old-page.md'
        old.write_text('working preview')
        with patch('prepare_docs_site.copy_published_docs', side_effect=ValueError('invalid docs')):
            with self.assertRaisesRegex(ValueError, 'invalid docs'):
                prepare_docs_site(root, output)
        self.assertEqual(old.read_text(), 'working preview')
        (site / 'node_modules').rmdir()
        with self.assertRaisesRegex(ValueError, 'dependencies are missing'):
            prepare_docs_site(root, output)
        self.assertEqual(old.read_text(), 'working preview')
        (site / 'node_modules').mkdir()
        with patch('prepare_docs_site.copy_published_docs',
                   side_effect=lambda _, dest: (dest / 'index.md').write_text('new docs')), old.open() as reader:
            prepare_docs_site(root, output)
            self.assertEqual(reader.read(), 'working preview')
        self.assertFalse(old.exists())
        self.assertEqual((output / 'index.md').read_text(), 'new docs')
        self.assertTrue((output / 'node_modules').is_symlink())

    def test_generators_reject_unrelated_nonempty_outputs(self):
        self.output.mkdir()
        keep = self.output / 'keep.txt'
        keep.write_text('input data')
        for operation in (export_user_kit, prepare_docs_site):
            with self.subTest(generator=operation.__name__):
                with self.assertRaisesRegex(ValueError, 'not owned'):
                    operation(ROOT, self.output)
                self.assertEqual(keep.read_text(), 'input data')

    def test_generators_reject_store_and_handoff_targets(self):
        root = self.directory / 'workspace'
        for operation in (export_user_kit, prepare_docs_site):
            for relative in ('build/macros', 'build/macros/new-output'):
                with self.subTest(generator=operation.__name__, relative=relative):
                    with self.assertRaisesRegex(ValueError, 'artifact store'):
                        operation(root, root / relative)
            for marker in ('artifact.json', 'tapeout.lock.json'):
                output = root / 'build/handoff'
                output.mkdir(parents=True, exist_ok=True)
                (output / marker).write_text('{}')
                for target in (output, output / 'new-output'):
                    with self.assertRaisesRegex(ValueError, 'existing handoff'):
                        operation(root, target)
                self.assertTrue((output / marker).is_file())
                (output / marker).unlink()

    def test_public_page_paths_cannot_escape_allowlisted_roots(self):
        root = self.directory / 'workspace'
        config = root / 'scripts/config/user-kit.json'
        config.parent.mkdir(parents=True)
        for locale in ('cn', 'en'):
            (root / 'user-kit/docs' / locale).mkdir(parents=True)
        secret = root / 'user-kit/docs/secret.md'
        secret.write_text('private document')
        for page in ('../secret.md', str(secret.resolve())):
            config.write_text(json.dumps({'pages': [page]}))
            with self.assertRaisesRegex(ValueError, 'invalid relative path'):
                copy_published_docs(root, self.output)
            self.assertEqual(secret.read_text(), 'private document')
            self.assertFalse((self.directory / 'secret.md').exists())
        (root / 'user-kit/docs/cn/index.md').symlink_to(secret)
        config.write_text(json.dumps({'pages': ['index.md']}))
        with self.assertRaisesRegex(ValueError, 'path escapes root'):
            copy_published_docs(root, self.output)

    def test_failed_publication_restores_previous_release(self):
        export_user_kit(ROOT, self.output)
        before = {p.relative_to(self.output): p.read_bytes()
                  for p in self.output.rglob('*') if p.is_file()}
        rename = Path.rename

        def fail_publication(source, destination):
            if source.name == 'kit' and source.parent.name.startswith('.kit-export-'):
                raise OSError('injected publication failure')
            return rename(source, destination)

        with patch.object(Path, 'rename', fail_publication):
            with self.assertRaisesRegex(OSError, 'injected publication failure'):
                export_user_kit(ROOT, self.output)
        after = {p.relative_to(self.output): p.read_bytes()
                 for p in self.output.rglob('*') if p.is_file()}
        self.assertEqual(before, after)
        self.assertFalse(self.output.with_name(self.output.name + '.previous').exists())

    def test_concurrent_generators_do_not_replace_each_others_output(self):
        lock = self.output.with_name(self.output.name + '.lock')
        with lock.open('w') as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            for operation in (export_user_kit, prepare_docs_site):
                with self.assertRaisesRegex(ValueError, 'another generator'):
                    operation(ROOT, self.output)
                self.assertFalse(self.output.exists())
        export_user_kit(ROOT, self.output)


if __name__ == '__main__':
    unittest.main()

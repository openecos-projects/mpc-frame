"""Exercise the actual publication script against local bare repositories."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / 'scripts/ci/publish_user_kit.sh'


@unittest.skipUnless(shutil.which('git') and shutil.which('rsync'), 'git and rsync required')
class UserKitPublishTest(unittest.TestCase):
    def run_command(self, *args, cwd=None):
        return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / 'public.git'
        self.target = self.root / 'checkout'
        self.export = self.root / 'export'
        self.run_command('git', 'init', '--bare', '--initial-branch=main', str(self.remote))
        self.run_command('git', 'clone', str(self.remote), str(self.target))
        self.run_command('git', 'config', 'user.name', 'test', cwd=self.target)
        self.run_command('git', 'config', 'user.email', 'test@example.invalid', cwd=self.target)
        (self.target / 'obsolete.txt').write_text('remove on sync')
        self.run_command('git', 'add', '.', cwd=self.target)
        self.run_command('git', 'commit', '-m', 'Initialize public repo', cwd=self.target)
        self.run_command('git', 'push', 'origin', 'main', cwd=self.target)
        self.initial = self.head()
        self.export.mkdir()
        for name in ('.gitignore', 'Makefile', 'README.md', 'macro.json.in', 'requirements.txt',
                     'scripts/macro.py', 'scripts/clean.py'):
            destination = self.export / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / 'user-kit' / name, destination)
        self.env = {**os.environ, 'SOURCE_SHA': 'a' * 40,
                    'SOURCE_REPOSITORY': 'team/private-frame', 'TARGET_REPOSITORY': 'team/public-kit'}

    def head(self):
        return self.run_command('git', '--git-dir', str(self.remote), 'rev-parse', 'main')

    def publish(self):
        return subprocess.run(['bash', str(SCRIPT), str(self.export), str(self.target)],
                              env=self.env, capture_output=True, text=True)

    def test_publication_preserves_history_deletes_stale_files_and_is_idempotent(self):
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        published = self.head()
        self.assertNotEqual(published, self.initial)
        self.assertEqual(self.run_command('git', '--git-dir', str(self.remote), 'rev-parse', 'main^'), self.initial)
        self.assertFalse((self.target / 'obsolete.txt').exists())
        self.assertEqual((self.target / '.gitignore').read_bytes(), (self.export / '.gitignore').read_bytes())
        self.assertIn('a' * 40, self.run_command('git', 'log', '-1', '--format=%s', cwd=self.target))
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.head(), published)
        (self.export / 'README.md').write_text('updated public guide')
        result = self.publish()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.run_command('git', '--git-dir', str(self.remote), 'rev-parse', 'main^'), published)

    def test_private_or_generated_export_entries_fail_before_sync(self):
        for name in ('integration', 'build', 'dist', 'macro.json', '.git', '.github'):
            with self.subTest(name=name):
                path = self.export / name
                path.write_text('unexpected export content')
                result = self.publish()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('unexpected export entry', result.stderr)
                self.assertEqual(self.head(), self.initial)
                self.assertTrue((self.target / 'obsolete.txt').exists())
                path.unlink()

    def test_same_repository_and_dirty_checkout_are_rejected(self):
        self.env['TARGET_REPOSITORY'] = self.env['SOURCE_REPOSITORY']
        self.assertNotEqual(self.publish().returncode, 0)
        self.env['TARGET_REPOSITORY'] = 'team/public-kit'
        (self.target / 'important-local.txt').write_text('keep')
        result = self.publish()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('uncommitted changes', result.stderr)
        self.assertEqual((self.target / 'important-local.txt').read_text(), 'keep')
        self.assertEqual(self.head(), self.initial)


if __name__ == '__main__':
    unittest.main()

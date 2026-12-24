"""Installation and template checks must resolve the same pinned Git source."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest

from fixtures import ROOT


class SetupTest(unittest.TestCase):
    def setUp(self):
        self.env = {k: v for k, v in os.environ.items()
                    if k not in ('MAKEFLAGS', 'MFLAGS', 'MAKEOVERRIDES', 'KIT_REPO',
                                 'KIT_CHECKOUT', 'KIT_COMMIT', 'MACRO_TOOLS')}

    def dry_run(self, **overrides):
        return subprocess.check_output(
            ['make', '-n', 'setup', 'kit-test', 'KIT_CHECKOUT=/dev/null'],
            cwd=ROOT, env={**self.env, **overrides}, text=True)

    def test_release_repository_override_reaches_install_and_template(self):
        for env, repo in [({}, 'https://github.com/openecos-projects/mpc-user-kit.git'),
                          ({'KIT_REPO': 'file:///local-mirror'}, 'file:///local-mirror')]:
            with self.subTest(repo=repo):
                commands = self.dry_run(**env)
                pin, = re.findall(r'--commit "([0-9a-f]{40})"', commands)
                self.assertIn(f'git+{repo}@{pin}', commands)
                self.assertIn(f'--repo "{repo}"', commands)

    def test_working_tree_override_is_explicit(self):
        commands = self.dry_run(MACRO_TOOLS='../working-kit')
        self.assertIn('tools="../working-kit"', commands)
        self.assertIn('-r requirements.txt "$tools"', commands)

    def test_shallow_sibling_installs_only_pinned_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            upstream, kit, frame = base / 'upstream', base / 'mpc-user-kit', base / 'frame'
            subprocess.run(['git', 'init', '-q', upstream], check=True)
            git = ['git', '-C', upstream, '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid']
            (upstream / 'version').write_text('pinned')
            subprocess.run([*git, 'add', 'version'], check=True)
            subprocess.run([*git, 'commit', '--no-gpg-sign', '-qm', 'fixture'], check=True)
            pin = subprocess.check_output([*git, 'rev-parse', 'HEAD'], text=True).strip()
            (upstream / 'version').write_text('newer')
            subprocess.run([*git, 'commit', '--no-gpg-sign', '-qam', 'newer'], check=True)
            subprocess.run(['git', 'clone', '-q', '--depth=2', upstream.as_uri(), kit], check=True)
            (kit / 'version').write_text('modified')
            (kit / 'untracked').touch()

            # Execute the setup recipe offline and capture the archive passed to pip.
            shutil.copytree(ROOT / 'integration/mk', frame / 'integration/mk')
            shutil.copy2(ROOT / 'Makefile', frame)
            bindir = frame / '.venv/bin'
            bindir.mkdir(parents=True)
            (bindir / 'python3').symlink_to(shutil.which('true'))
            python = bindir / 'python'
            python.write_text('#!/bin/bash\nset -eu\n[[ $1 == -m && $2 == pip && $3 == install ]]\n'
                              'cp "${!#}" captured.tar.gz\n')
            python.chmod(0o755)
            scratch = base / 'scratch'
            scratch.mkdir()
            env = dict(self.env, PATH=f"{bindir}:{self.env['PATH']}", TMPDIR=str(scratch))
            subprocess.run(['make', 'setup', f'KIT_COMMIT={pin}', 'MAKE=true'], cwd=frame,
                           env=env, check=True, stdout=subprocess.DEVNULL)
            with tarfile.open(frame / 'captured.tar.gz') as archive:
                self.assertEqual(archive.extractfile('mpc-user-kit/version').read(), b'pinned')
                self.assertNotIn('mpc-user-kit/untracked', archive.getnames())
            self.assertEqual(list(scratch.iterdir()), [])

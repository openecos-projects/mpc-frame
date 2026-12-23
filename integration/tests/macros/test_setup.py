"""Installation and template checks must resolve the same pinned Git source."""
import os
import re
import subprocess
import unittest

from fixtures import ROOT


class SetupTest(unittest.TestCase):
    def dry_run(self, **overrides):
        env = {k: v for k, v in os.environ.items()
               if k not in ('MAKEFLAGS', 'MFLAGS', 'MAKEOVERRIDES', 'KIT_REPO', 'MACRO_TOOLS')}
        return subprocess.check_output(
            ['make', '-n', 'setup', 'kit-test', 'KIT_CHECKOUT=/dev/null'],
            cwd=ROOT, env={**env, **overrides}, text=True)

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
        self.assertIn('-r requirements.txt "../working-kit"', commands)

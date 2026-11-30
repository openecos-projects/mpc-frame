# User Kit publication

[中文说明](../cn/maintainer-release.md)

`scripts/config/user-kit.json` allowlists files and pages. `make export-user-kit` produces dist/user-kit/ containing single-macro tools, templates, bilingual public docs, and LICENSE when present. It excludes Git history, generated user data, FrameTop, reference sources, slot plans, and private scripts. The site uses the same pages allowlist and public Markdown under user-kit/docs/.

.github/workflows/user-kit.yml runs for relevant changes to User Kit, export entry points, compiler installation, or publication scripts on main. PRs only validate. Successful main push runs publish automatically to the separate User Kit repository. Manual runs default publish to false; enable it to publish. Later runs do not cancel an active main publication, while obsolete PR validation runs are cancelled.

CI first checks the Git index for generated outputs, then tests the publication script against temporary local Git repositories, then exports the kit and exercises init, doctor, check, trace, and export. It reexports clean contents and uploads the macro-user-kit artifact. The publish job downloads that exact tested artifact instead of exporting another revision. Missing configuration produces an explicit publication failure; the exported artifact remains downloadable.

Configure the first publication in this order:

1. Make the source integration repository private and restrict access to the team before pushing private integration sources. Directory boundaries do not change GitHub visibility.
2. Create a separate User Kit repository and initialize main, for example with a README, for users to clone.
3. Set the source Actions variable USER_KIT_REPOSITORY to owner/repo.
4. Set the source Actions secret USER_KIT_TOKEN to a credential with target Contents: read and write permission. The default GITHUB_TOKEN is not used for cross-repository pushes. Target main rules must allow the publication identity to push directly.
5. Stage local sources and run make source-tree-check, commit a branch, and create a PR. Require CI and User Kit export tests in source main merge rules before merging.
6. After merging, check that export-and-test and publish succeed in the User Kit workflow. A manual run on main with publish enabled is also supported.

The publish job waits only for export-and-test in the same workflow, not the separate CI workflow. Enforce complete regression checks through source main merge rules.

The target must differ from the source. scripts/ci/publish_user_kit.sh rejects private directories and generated state in the artifact, refreshes target main, synchronizes exported files including removals, and creates a normal commit recording the source SHA. Identical contents produce no new commit. The target retains its own history without private source parents or force pushes. Concurrent target updates cause an ordinary push failure instead of overwriting them.

Users clone the separate target repository. CI maintains its contents as a mirror; direct edits may be overwritten or deleted on the next synchronization. Make source changes in the source repository user-kit/ tree. Maintainers configure repository creation, visibility, credentials, and branch rules on GitHub.

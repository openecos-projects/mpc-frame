# Repository Maintenance and Publication

[中文说明](../cn/maintainer-release.md)

`mpc-frame` and `mpc-user-kit` are both public repositories with separate source trees and histories. `mpc-frame` serves developers: it receives macro netlists, integrates FrameTop, and exports the top-level handoff. `mpc-user-kit` is the user source entry point, containing the design template, validation and export tools, user tests, and bilingual user documentation. The split separates ownership; it is not an access-control boundary.

Develop the User Kit template, tools, tests, and user documentation directly on `main` in [mpc-user-kit](https://github.com/openecos-projects/mpc-user-kit). Its CI validates the source and template workflow. Documentation Pages deploys changes merged to `main` to the [user documentation site](https://openecos-projects.github.io/mpc-user-kit/). `mpc-frame` runs only source checks, integration regression, and reference regression. Its old Pages site is unpublished and will not republish user docs.

The shared macro package contract has one implementation in User Kit's `src/mpc_macro`. `MACRO_TOOLS` in `integration/mk/common.mk` pins a validated User Kit commit so updates cannot silently affect integration. After changing shared tools, validate and push User Kit first, then update that pinned commit, run the full integration regression in `mpc-frame`, and submit the change:

```sh
# In mpc-frame; on GPU hosts, use a local User Kit checkout to avoid fetching over GitHub HTTPS
make setup MACRO_TOOLS=../mpc-user-kit
make docs-check manifest-test
make regression
make technology-test
git add -A
make source-tree-check
git diff --cached --check
```

User Kit-only template or documentation changes do not require an `mpc-frame` update. Integration-only changes do not trigger or publish User Kit documentation. Push changes to the corresponding repository's `main` and confirm its CI passes. Only the User Kit repository has a user-documentation Pages workflow.

The old `release/user-kit` branch and the main repository's Pages publication entry point have been removed. The main repository keeps the developer README and integration docs; user onboarding is maintained on the separate User Kit documentation site. No cross-repository publication token or source mirroring is used.

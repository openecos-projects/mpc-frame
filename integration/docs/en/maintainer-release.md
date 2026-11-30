# Repository Maintenance and Publication

[中文说明](../cn/maintainer-release.md)

The repositories own separate source trees and histories. mpc-frame remains Public and serves as the developer integration repository. Users clone mpc-user-kit directly for templates, tools, tests, user documentation, and the Pages workflow. Commit User Kit changes directly to its main branch. This repository neither exports nor mirrors User Kit and has no release/user-kit publication branch.

The public macro contract has one implementation: src/mpc_macro in User Kit. Integration installs the mpc-macro package. MACRO_TOOLS in integration/mk/common.mk pins a Git commit so User Kit main updates do not silently affect integration. For joint development, run `make setup MACRO_TOOLS=../mpc-user-kit`, validate both repositories, then update the default dependency to a published immutable commit.

For initial remote publication, create and push the independent User Kit main first, verify that this repository's MACRO_TOOLS URL and commit are accessible, then push integration. User Kit starts with its own initial commit; never publish it from a branch or history of the integration repository. Update the dependency URL if the remote address changes. Configure User Kit Settings → Pages to use GitHub Actions. The integration repository needs no user documentation site or cross-repository write token.

Before each submission, run:

```sh
make setup
make docs-check manifest-test
make regression
make technology-test
git add -A
make source-tree-check
git diff --cached --check
```

CI runs source checks, integration regression, and reference regression on main pushes, PRs, and manual dispatch. Require these checks when protecting main. Keep generated outputs, delivery inputs, and installed tools out of commits; archive acceptance records outside the repository.

If a remote release/user-kit branch exists, migrate users to the new repository before a maintainer deletes that remote branch. Removing publication configuration does not delete remote branches or history. The integration repository remains Public; the split separates ownership and entry points, rather than restricting access. Unpublish its old Pages site under Settings → Pages to avoid serving deleted branches and obsolete workflows. Deleting a workflow file does not remove an already deployed site.

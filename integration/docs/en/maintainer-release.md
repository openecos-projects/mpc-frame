# Repository maintenance and release

[中文说明](../cn/maintainer-release.md)

[mpc-user-kit](https://github.com/openecos-projects/mpc-user-kit) maintains the template, tools, tests and [user documentation](https://openecos-projects.github.io/mpc-user-kit/). Frame maintains import, top-level assembly, the reference design and ECC integration. Both repositories are public. The shared contract lives in the Kit's `src/mpc_macro`.

## Joint development

`KIT_COMMIT` in [common.mk](../../mk/common.mk) pins a full SHA. `make setup` installs that commit from `../mpc-user-kit` when available. For a shallow clone containing the commit, setup uses `git archive` to extract the pinned files, ignores local edits and untracked files, and removes the temporary archive on exit. If the sibling or commit is missing, setup uses GitHub. Use `make setup MACRO_TOOLS=../mpc-user-kit` explicitly to test uncommitted changes. `make kit-test` always extracts the pinned template.

## Release checks

In a clean clone, select GitHub as the Kit source. Verify the installed revision and the `mpc109-v1` interface. Use one format 3 export for direct, BP and multiplied clocks. Check the reset protocol, handoff manifest, process models, target frequency and CI results in both repositories.

```sh
unset MACRO_TOOLS
export KIT_REPO=https://github.com/openecos-projects/mpc-user-kit.git
make setup
make source-tree-check docs-check preflight
make pll-verify
make technology-test kit-test
make regression
make reference-test REFERENCE_PLL=1
make management-rom-check management-test
git diff --check
```

Repeat [ECC checks](ecc.md) for changed hardware inputs. Retain commit IDs, assembly, tool and process inputs, complete results and failed attempts. All modes use a filled DEF with an abstract PLL.

## Distribution

Review source permissions and provenance before release. Preserve third-party notices and document the project's licensing terms. `make pll-setup` fetches pinned views. The upstream [PLL license](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L7) is pending. Exclude installed tools, download caches, user archives, ECC workspaces and [generated handoffs](tapeout.md) containing models from public releases. Simulation, built-in DRC and merge integrity checks do not establish foundry signoff.

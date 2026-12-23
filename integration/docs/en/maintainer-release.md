# Repository maintenance and release

[中文说明](../cn/maintainer-release.md)

[mpc-user-kit](https://github.com/openecos-projects/mpc-user-kit) maintains the template, tools, tests and [user documentation](https://openecos-projects.github.io/mpc-user-kit/). Frame maintains import, top-level assembly, the reference design and ECC integration. Both repositories are public. The shared contract lives in the Kit's `src/mpc_macro`.

## Joint development

`KIT_COMMIT` in [common.mk](../../mk/common.mk) pins a full SHA. `make setup` installs that Git commit from `../mpc-user-kit` if available, otherwise from GitHub. Use `make setup MACRO_TOOLS=../mpc-user-kit` explicitly to test uncommitted changes. `make kit-test` always extracts the pinned template.

## Release checks

1. Validate the Kit and make the commit available on a candidate branch or tag. Pin the final SHA in Frame. Update the pin when adopting a different template for joint tests.
2. Run the following in a clean Frame clone. Select GitHub explicitly to exclude local repositories. Verify CI results for both candidate commits.
3. Test a plain RTL archive without clock metadata, a board design and a PLL design. Format 3 board exports omit `clock` and resolve to 50 MHz. PLL exports must declare 100 MHz. Upgrade importers that reject PLL exports. Check process dependencies separately and remap and validate netlists targeting other libraries.
4. Upgrade all receiving installations before switching the default Kit export and Pages. To roll back, stop new exports first and keep a compatible importer available until outstanding archives have been processed.

```sh
unset MACRO_TOOLS
export KIT_REPO=https://github.com/openecos-projects/mpc-user-kit.git
make setup
make source-tree-check docs-check manifest-test
make pll-setup
make technology-test pll-test kit-test
make regression
make reference-test REFERENCE_PLL=1
git diff --check
```

Repeat [ECC checks](ecc.md) for changed hardware inputs. Retain commit IDs, assembly, tool and process inputs, complete results and failed attempts. Distinguish the board and abstract PLL scopes.

## Distribution

Review source permissions and provenance before release. Preserve third-party notices and document the project's licensing terms. `make pll-setup` fetches pinned views. The upstream [PLL license](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L7) is pending. Exclude installed tools, download caches, user archives, ECC workspaces and [generated handoffs](tapeout.md) containing models from public releases. Simulation, built-in DRC and merge integrity checks do not establish foundry signoff.

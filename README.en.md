# MPC Frame Developer Workspace

[中文说明](README.md)

This repository receives macro signal netlists, validates interfaces, generates FrameTop, and exports RTL and filelists for the team's backend flow. The integration repository remains Public. User templates, macro export tools, and user documentation are maintained in the separate [mpc-user-kit repository](https://github.com/openecos-projects/mpc-user-kit); onboarding is covered by the [user documentation site](https://openecos-projects.github.io/mpc-user-kit/).

```sh
make setup
# Local joint development: make setup MACRO_TOOLS=../mpc-user-kit
# Put netlists in integration/incoming/ and edit integration/assembly.json.
make integrate
make tapeout-export
```

`make setup` installs the pinned Git commit from an adjacent `../mpc-user-kit` clone containing that commit or from GitHub. Set `MACRO_TOOLS` explicitly to test a local working tree. Follow the [release checks](integration/docs/en/maintainer-release.md) to verify GitHub installation separately.

After [configuring ECC and ICsprout55](integration/docs/en/ecc.md), run `make ecc-drc ECC_RUN=chip-drc` for synthesis through built-in DRC on the filled DEF. Find the result and layout paths in `build/ecc/chip-drc/drc-summary.json`.

The SoC contains one [shared PLL](integration/docs/en/pll.md). `make setup` installs and verifies the upstream views. Users connect only `clock`. During reset drive `user_io[6:0]` to select the slot and `user_io[72:60]` to select 50 MHz direct, 25 MHz BP or integer multiplication. Release both groups at deassertion for [73 bidirectional user IOs](integration/docs/en/io-map.md). `REFERENCE_PLL=1` configures reference firmware and simulation for 100 MHz. Hardware follows the pins.

```text
integration/
  assembly.json          Macro inputs, slots, and optional views
  libraries.json         Technology functional models and default dependencies
  backend/               ECC project, timing and IO-ring configuration
  rtl/                   FrameTop, clock/reset, and IO control
  scripts/               Integration, tapeout export, and regression tools
  tests/                 Framework and macro package compatibility tests
  reference/             Reference SoC and software regression
  technology/            IO, standard cell models, and backend constraints
  docs/                  Bilingual developer documentation
scripts/                 Source checks, documentation checks, and cleanup
build/                   Reproducible assembly caches and test outputs (untracked)
dist/                    Top-level delivery packages (untracked)
```

The root Makefile is the developer entry. Run `make` for help. Preview cleanup with `make clean-dry-run`; `make clean` removes builds and caches while preserving inputs, deliveries, and tools. Before committing, run `git add -A` and `make source-tree-check docs-check`. This repository has no User Kit publication branch or file synchronization to the user repository.

[Integration](integration/docs/en/integration.md) · [CX55 handoff](integration/docs/en/tapeout.md) · [Verification](integration/docs/en/verification.md) · [Generated files](integration/docs/en/generated-files.md) · [Repository maintenance](integration/docs/en/maintainer-release.md) · [IO mux PPA](integration/docs/en/mux-ppa.md) · [ECC backend](integration/docs/en/ecc.md) · [Management register proposal](integration/docs/en/control-plane.md)

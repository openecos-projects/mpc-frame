# MPC Frame Developer Workspace

[中文说明](README.md)

Use this repository to inspect submissions, assemble FrameTop and export a logical handoff. The integration team implements the frame and user macros separately and manages physical views and layout merging. Macro authors can start with the [User Kit](https://github.com/openecos-projects/mpc-user-kit) and its [documentation](https://openecos-projects.github.io/mpc-user-kit/).

```sh
make setup
# Specify submissions, netlists and slots in integration/assembly.json.
make preflight
make integrate
make tapeout-export
```

`make setup` installs the [pinned Kit revision](integration/mk/common.mk) from an adjacent `../mpc-user-kit` repository or GitHub. Use Python 3.12 and Verilator 5.050. Users can keep `MacroTop`. Preflight inspects each submission independently. The integration team coordinates names before combined assembly. Export runs lint and supplied tests again. See [handoff coverage](integration/docs/en/tapeout.md).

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

Run `make` for help and `make clean-dry-run` to preview cleanup. The `make clean` target removes builds and caches while preserving inputs, deliveries and tools.

[Integration](integration/docs/en/integration.md) · [CX55 handoff](integration/docs/en/tapeout.md) · [Verification](integration/docs/en/verification.md) · [Generated files](integration/docs/en/generated-files.md) · [Repository maintenance](integration/docs/en/maintainer-release.md) · [IO mux PPA](integration/docs/en/mux-ppa.md) · [ECC backend](integration/docs/en/ecc.md)

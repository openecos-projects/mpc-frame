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

The manager reads one synchronous 256×32 ROM on the 50 MHz board clock. Run `make management-rom-test` with the portable firmware model. Before running ECC, prepare the matching [ROM compiler views](integration/docs/en/ecc.md).

After [configuring ECC and ICsprout55](integration/docs/en/ecc.md), run `make ecc-drc ECC_RUN=chip-drc` for synthesis through built-in DRC on the filled DEF. Find the result and layout paths in `build/ecc/chip-drc/drc-summary.json`.

The SoC uses one [shared PLL](integration/docs/en/pll.md). `make setup` verifies the models. Users connect a single `clock`. The board uses [9 dedicated configuration pins](integration/docs/en/io-map.md). `slot_sel[4:0]` selects the slot. `pll_en` and `pll_cfg[2:0]` select direct 50 MHz, BP 25 MHz or seven PLL frequencies from 100 to 400 MHz in 50 MHz steps. `mgmt_en=1` lets the [UART management CPU](integration/docs/en/control-plane.md) take priority. Drive it low for hardware fallback. The 123 signal pins include 109 dedicated user IOs. `REFERENCE_PLL=1` sets 100 MHz for reference firmware and simulation.

Run `make integrate` to inspect the upstream model at `build/assembly/pll/verilog/PLL_TOP.behavioral.v`. The [simulation adapter](integration/rtl/FramePllSim.sv) powers the model only in simulation. All six chip PLL supply pins remain open for power integration.

The default assembly contains only the reference SoC in slot 0. The `macros` list is empty. The five-bit `slot_sel` addresses slots 0–31. Slots 1–31 are available for user designs. The manager is a direct child of `FrameTop` and occupies no slot. For hardwired reference boot use `slot_sel=0`, `mgmt_en=0` and `pll_en=0`.

```text
integration/
  assembly.json          Macro inputs, slots, and optional views
  libraries.json         Technology functional models and default dependencies
  backend/               ECC project, timing and IO-ring configuration
  rtl/                   FrameTop, clock/reset, and IO control
  management/            Controller firmware and UART host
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

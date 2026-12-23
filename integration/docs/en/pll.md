# Shared PLL for user designs and the reference SoC

[中文说明](../cn/pll.md)

Each user design selects a clock at export. Slots 1–127 can use 100 MHz independently of slot 0, including when the reference SoC is absent. The frame instantiates one PLL. Only the selected slot receives a clock and accesses IO. An omitted declaration selects the 50 MHz board clock.

## User setup

Add this field at the top level of the User Kit `macro.json` alongside `top`, `rtl` and `tests`.

```json
{"clock": {"source": "pll", "frequency_mhz": 100}}
```

Keep the five `mpc66-v1` ports and use `clock` in RTL. `source` selects `board` at 50 MHz or `pll` at 100 MHz. The optional `frequency_mhz` must match as an integer. The template bench derives an ideal clock from `` `MPC_CLOCK_MHZ ``. Match this frequency in custom benches. Run `make check` and `make export` in the user project and submit the tar from `dist/`. Repeat these steps after changing the clock.

## Developer setup

Prepare the tools from the [developer guide](../../../README.en.md). Use `make setup MACRO_TOOLS=../mpc-user-kit` for local development. Put the archive under `integration/exports/` and use its actual filename in `integration/assembly.json`. This example contains one user design.

```json
{"reference": false, "macros": [{"slot": 42, "rtl_export": "exports/user.tar"}]}
```

```sh
make pll-setup
make integrate
make regression
make tapeout-export TAPEOUT_OUTPUT=build/handoff-user-pll
make ecc-drc ECC_RUN=user-pll
make ecc-status ECC_RUN=user-pll
```

The [assembly](integration.md) inherits `clock` from the export, including when a netlist accompanies it. A conflicting declaration fails integration. For a standalone signal netlist specify `"clock": {"source": "pll"}` in its slot entry. Logical integration accepts these netlists. ECC needs physical views for user hard macros. The example above uses synthesizable RTL.

With `reference` set to `true`, slot 0 defaults to 50 MHz. Add `REFERENCE_PLL=1` to each build command for slot 0 to share the PLL. This flag requires the reference SoC. `make integrate` uses a placeholder in slot 0. Full firmware simulation and CX55 handoffs use the real SoC. See [ECC](ecc.md) for the backend environment.

```sh
make regression REFERENCE_PLL=1
make reference-test REFERENCE_PLL=1 REFERENCE_TEST=psram FAST_FLASH=0 FAST_PSRAM=0
make ecc-drc REFERENCE_PLL=1 ECC_RUN=shared-pll
```

`make pll-setup` downloads the [pinned PLL_V02p2 bundle](https://github.com/openecos-projects/ics55_ecos_pll/tree/ada5bed6c7997c6737af173830a23ab1b43caf19) using curl into the ignored `.local/ics55_ecos_pll` directory. To use an existing copy, set `ICS55_PLL_ROOT` to its absolute path. `make pll-verify` checks all original files against the [manifest](../../technology/cx55/pll.sha256). Give each assembly and configuration a fresh output directory and ECC run name. The upstream license is pending. Confirm redistribution rights before sharing the handoff.

## Clock and reset

[FrameTop](../../rtl/FrameTop.sv) connects `u_pll` by name. The [controller](../../rtl/FramePllControl.sv) runs from the ungated board clock. Selecting any PLL slot starts the divide-by-two reference before EN. With `BP=0`, `N=32`, `SELECT=0` and `OD=3`, REFCLK is 25 MHz, the VCO is 800 MHz and CKOUT1 is 100 MHz. Rebuild with the direct configuration for 50 MHz. The macro's own bypass would deliver 25 MHz. Software cannot switch the clock live.

The [macro specification](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L65-L97) gives a typical startup time of 15 µs and exposes no LOCK output. After EN the controller waits 1024 board cycles (20.48 µs), checks divided output activity and synchronizes gate release. Two rising slot edges under reset precede reset release and IO enable. Once the guard interval expires, 32 board cycles without a synchronized feedback transition latch a fault and isolate the selected slot. Recover through the [external reset and selection protocol](design-control.md).

Feedback detects activity only. It cannot prove frequency accuracy, analog lock or a maximum acquisition time. Detection requires a running board clock. The vendor model can keep oscillating after REFCLK stops, so the standalone test interrupts the output before feedback and gating. Device characterization and hardware checks remain necessary.

## Verification and handoff

`make user-pll-test` exports two designs through the User Kit. It checks a single user, repeated instances, mixed clocks and a shared PLL, verifying clock periods, reset, IO at the pads and fault isolation. Full regression reads `assembly.lock.json` and runs `make pll-test` whenever a slot uses the PLL. It skips reference firmware when `reference=false`.

`make pll-test` includes the user tests and checks startup, frequency, reset, a stopped output and restart. It then exercises a relocated package with the real 9T, CDG and PLL models. The mixed assembly covers user slot 7, empty slot 127, aborted startup, the reference Flash command and reselection. The full PLL regression includes this test and runs boot, UART, GPIO and PSRAM with [timed simulation](../../reference/docs/verilator.en.md). The CPU, timer and generated SoC package use the selected 50 or 100 MHz clock.

Simulation uses the original behavioral model. Synthesis uses a separate declaration with an explicit blackbox attribute. The handoff retains the original views and hashes. Its SDC preserves the divide-by-two and multiply-by-two relationships. ECC uses two physical clock roots, the 20 ns board port and 10 ns `u_pll/CKOUT1`. The divider drives the REFCLK input. This avoids overlapping CTS ownership and generated-clock Tcl loops unsupported by ECC's native reader.

The abstract layout uses a 200 µm × 120 µm LEF. The three Liberty files provide pin information without internal timing arcs. MAX/WCL, TYP and MIN/ML load max, typ and min respectively. For this experiment AVDD, DVDD and DVDD_DRV map to VDD, while AVSS, DVSS and DVSS_DRV map to VSS. The final analog supply and ground plan requires separate review.

PLL projects set the ECC placement density target to 0.55. Direct projects use the tool default. Use `ECC_PLACEMENT_DENSITY` to override the target with a value above 0 and at most 1. This keeps `core_util` and the die dimensions unchanged. Revalidate in a new `ECC_RUN` after changing the target.

In PLL mode `drc-summary.json` records `filled_def_with_abstract_pll`. The checks cover macro count, placement, pin associations, routed connectivity and ECC's built-in DRC on the filled DEF. The public bundle omits PLL GDS, so `gds_verified=false`. Direct builds retain the GDS merge integrity check. Timing closure, internal macro geometry and foundry signoff remain outside both scopes.

# Shared SoC PLL and dual configuration

[中文说明](../cn/pll.md)

[FrameTop](../../rtl/FrameTop.sv) instantiates exactly one `PLL_TOP u_pll`. Slots 0–31 use the same controls. Only the selected, populated slot can receive a clock and drive pads. All clock modes also work with the reference design disabled.

## User design

Use the [`mpc109-v1` interface](io-map.md) and use only `clock`. The Kit manifest, exports and [assembly entries](integration.md) reject clock-source fields. Users need no PLL instance or configuration ports. The template bench uses an ideal 50 MHz clock. Agree on frequency, divider settings and timing budgets for frequency-sensitive logic such as a UART.

Run `make export`. The same RTL archive can be exercised at multiple frequencies. A netlist has the same clock port and must meet the intended operating frequency. All bits are available in operation. Allow the clock to stop and disable outputs in reset.

## Board procedure

Keep the 50 MHz board clock running and tie `mgmt_en` low. Wire `slot_sel[4:0]`, `pll_en` and `pll_cfg[2:0]` as in the [pin map](io-map.md) and follow the [reset protocol](design-control.md). With `pll_en=0` the board clock passes through regardless of `pll_cfg`. With `pll_en=1` the [preset decoder](../../rtl/FramePllPreset.sv) maps `000` to BP and the remaining codes to `50 × (cfg + 1)` MHz.

Under [UART](control-plane.md) control, bits `[19:7]` of the 20-bit profile specify `{EN,BP,N[7:0],SELECT,OD[1:0]}` directly. Set `[6:5]` to zero and use `[4:0]` for the slot. The table gives the equivalent UART fields.

| `pll_en` | `pll_cfg[2:0]` | N | SELECT | OD | UART `[19:7]` | Slot clock |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Any | Any | Any | Any | `0x0000` | 50 MHz direct, macro EN and REFCLK low |
| 1 | `000` | Any | Any | Any | `0x1800` | 25 MHz, BP passes REFCLK |
| 1 | `001` | 32 | 0 | 3 | `0x1103` | 100 MHz |
| 1 | `010` | 24 | 0 | 2 | `0x10C2` | 150 MHz |
| 1 | `011` | 32 | 0 | 2 | `0x1102` | 200 MHz |
| 1 | `100` | 40 | 0 | 2 | `0x1142` | 250 MHz |
| 1 | `101` | 24 | 0 | 1 | `0x10C1` | 300 MHz |
| 1 | `110` | 28 | 0 | 1 | `0x10E1` | 350 MHz |
| 1 | `111` | 32 | 0 | 1 | `0x1101` | 400 MHz |

The board clock divides by two to produce a 25 MHz REFCLK. In multiplier mode `FVCO = 25 × N × (1 + SELECT)` MHz and `FOUT = FVCO / 2^OD` for OD from 0 to 3. The [PLL_V02p2 specifications](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L65-L97) require N ≥ 17 and a 500–1200 MHz VCO. The [hardware decoder](../../rtl/FramePllDecode.sv) accepts only exact outputs of 100, 150, 200, 250, 300, 350 or 400 MHz. The table lists one board preset per frequency. UART also supports six other `N,SELECT,OD` tuples. At 150 MHz use `48,0,3` or `24,1,3`, at 250 MHz use `20,0,1` or `20,1,2`, and at 300 MHz use `48,0,2` or `24,1,2`. All other multiplier settings are rejected. Achievable frequency depends on the clock path and design timing.

All binary pin combinations are defined. Selecting an empty slot keeps EN and REFCLK low, gates closed, resets asserted and pad drivers off. Four-state simulation also checks isolation for unknown required bits. Hardware cannot reliably detect floating or metastable inputs. The [manager](control-plane.md) rejects empty slots and invalid multiplier tuples and preserves the live state.

## Startup and clock loss

The [controller](../../rtl/FramePllControl.sv) starts in the board domain. BP and multiplier modes both supply two full 25 MHz REFCLK periods, then assert EN on the next falling edge, 100 ns after the first REFCLK rising edge. BP uses a safe internal tuple `32,0,3` and selects the macro bypass pin. Direct mode skips PLL startup. Disable stops EN and REFCLK. The chip integrator owns the supply connections.

The macro has no LOCK output and specifies 15 µs typical startup only. After EN, the controller waits 1024 board cycles (20.48 µs) and checks activity with a cross-domain request and acknowledgment. The gate opens in a low phase. The slot receives at least two rising edges under reset before reset and IO isolation release. After 32 board cycles without a response the fault latches. Isolation works even on a high stall. The gate closes when the clock returns low.

Activity detection relies on the board clock. It cannot guarantee frequency accuracy, lock or worst-case acquisition time. The vendor model may continue oscillating after a reference loss. Tests inject a stall before gating.

## Integration and validation

`make setup` installs the pinned Kit and invokes `make pll-setup`. Set `ICS55_PLL_ROOT` for local upstream views. `make pll-verify` checks the [manifest](../../technology/cx55/pll.sha256). The upstream model is cached at `.local/ics55_ecos_pll/verilog/PLL_TOP.behavioral.v` by default. After `make integrate`, inspect `build/assembly/pll/verilog/PLL_TOP.behavioral.v`. The handoff uses its own copy in `simulation.f`. The User Kit exports the design and tests with a single clock input.

The [simulation adapter](../../rtl/FramePllSim.sv) supplies ideal power to the model. The upstream model checks all six rails before starting. Synthesis uses the `PLL_TOP` blackbox with all six supply pins open in [FrameTop](../../rtl/FrameTop.sv).

An assembly with a single user slot looks like this.

```json
{"reference": false, "macros": [{"slot": 1, "rtl_export": "exports/user.tar"}]}
```

```sh
make integrate
make regression
make kit-test
make tapeout-export TAPEOUT_OUTPUT=build/handoff-200 PLL_TIMING=32,0,2
make ecc-drc ECC_RUN=user-200 PLL_TIMING=32,0,2
make ecc-audit ECC_RUN=user-200
```

`REFERENCE_PLL=1` requires slot 0 and configures reference firmware, the SoC package and [reference simulation](../../reference/docs/verilator.en.md) for 100 MHz. The default is 50 MHz. Dedicated pins or the management CPU select the actual mode. Only these two reference firmware configurations are tested. Adapt firmware and peripherals for other rates. `make reference-test` and `make reference-test REFERENCE_PLL=1` cover boot, UART, GPIO and PSRAM.

`make pll-preset-test` checks the standalone preset decoder. `make user-pll-test` sweeps 512 combinations of slot and PLL input pins through process pads and checks all 8192 raw PLL fields at the decoder. It measures the seven board presets and all 13 multiplier tuples via accelerated UART (16 board cycles per bit). It also checks UART takeover at 400 MHz and fallback to 50 MHz at the default 115200 baud, reset sequencing, pad ownership and clock loss. `make kit-test` exercises one template export at multiple rates and in repeated slots. `make pll-test` adds the controller, high and low stalls, restart, interrupted startup and reference XIP. Full regression always runs PLL tests.

## Backend scope

`PLL_TIMING` sets only the CKOUT1 constraint in the [handoff SDC](tapeout.md) and [ECC](ecc.md). The default `32,0,3` gives 10 ns. Use `bp` for 40 ns or pass a valid `N,SELECT,OD`. The board root stays at 20 ns. The portable SDC also describes REFCLK divide-by-two. Check timing, IO budgets and CDC separately per operating mode. A constraint leaves pad settings and user exports unchanged.

Simulation uses the original behavioral model. Synthesis uses an explicit blackbox. ECC placement targets 0.55 density by default. Override with `ECC_PLACEMENT_DENSITY` greater than 0 and at most 1. Choose a new `ECC_RUN` when inputs change. The macro LEF measures 200 µm × 120 µm. MAX/WCL, TYP and MIN/ML use max, typ and min Liberty views without internal timing arcs. ECC leaves `AVDD`, `AVSS`, `DVDD`, `DVSS`, `DVDD_DRV` and `DVSS_DRV` out of global connections. Update the supply contract and verify connectivity after integrating the chip power network.

`filled_def_with_abstract_pll` in `drc-summary.json` covers synthesized instance count, placement, pin associations, connectivity and ECC checks on the filled DEF. The upstream bundle lacks PLL GDS, so `gds_verified=false`. Internal geometry, timing closure, analog performance and foundry signoff are outside scope. Exclude downloaded views and model-bearing handoffs from public releases pending licensing review.

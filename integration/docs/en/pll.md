# Shared SoC PLL and reset straps

[中文说明](../cn/pll.md)

[FrameTop](../../rtl/FrameTop.sv) instantiates exactly one `PLL_TOP u_pll`. Slots 0–127 use the same controls. Only the selected, populated slot can receive a clock and drive pads. All clock modes also work with the reference design disabled.

## User design

Use the [`mpc73-v1` interface](io-map.md) and use only `clock`. The Kit manifest, exports and [assembly entries](integration.md) reject clock-source fields. Users need no PLL instance or configuration ports. The template bench uses an ideal 50 MHz clock. Agree on frequency, divider settings and timing budgets for frequency-sensitive logic such as a UART.

Run `make check export`. The same RTL archive can be exercised at multiple frequencies. A netlist has the same clock port and must meet the intended operating frequency. Ignore `io_in[72:53]` during reset. All bits are available in operation. Allow the clock to stop and disable outputs in reset.

## Board procedure

1. Supply a continuous 50 MHz clock. Follow the [reset protocol](design-control.md) and assert `reset` synchronously for at least 20 rising edges. Wait until the chip releases the pads before driving straps. The bench waits a board cycle. Account for actual IO disable time on hardware.
2. Drive `user_io[6:0]` for the slot and `user_io[72:60]` as shown below. Hold all selection bits stable across at least the last two rising edges under reset with adequate setup and hold. Set the 13 clock bits to zero for direct operation. Avoid floating inputs.
3. Release reset synchronously and relinquish the strap drivers at deassertion. Switch to the user's IO protocol before its outputs enable. Permanent strong pulls can interfere with those outputs.
4. All 73 payload bits are available at runtime. Changes on the pins cannot reselect the clock or slot. Repeat the whole reset sequence to change slot, retune or recover from a clock fault.

| External pads | During reset | User bits during operation |
| --- | --- | --- |
| `user_io[6:0]` | `design_id[6:0]` | 72:66 |
| `user_io[72]` | `pll_en` | 65 |
| `user_io[71]` | `pll_bp` | 64 |
| `user_io[70:63]` | `pll_n[7:0]` | 63:56 |
| `user_io[62]` | `pll_select` | 55 |
| `user_io[61:60]` | `pll_od[1:0]` | 54:53 |

| `pll_en` | `pll_bp` | N | SELECT | OD | Example word | Slot clock |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | Any | Any | Any | Any | `0x0000` | 50 MHz direct, macro EN and REFCLK low |
| 1 | 1 | Any | Any | Any | `0x1800` | 25 MHz, BP passes REFCLK |
| 1 | 0 | 32 | 0 | 3 | `0x1103` | 100 MHz |
| 1 | 0 | 32 | 0 | 2 | `0x1102` | 200 MHz |
| 1 | 0 | 20 | 1 | 2 | `0x10A6` | 250 MHz |

The board clock divides by two to produce a 25 MHz REFCLK. In multiplier mode `FVCO = 25 × N × (1 + SELECT)` MHz and `FOUT = FVCO / 2^OD` for OD from 0 to 3. The [PLL_V02p2 specifications](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L65-L97) require N ≥ 17 and a 500–1200 MHz VCO. Use N=20–48 for SELECT=0 or N=17–24 for SELECT=1. The 148 tuples span 62.5–1200 MHz with some equivalent frequencies. Achievable frequency depends on the clock path and design timing.

Invalid multiplier combinations and empty slots leave EN and REFCLK low, gates closed, resets asserted and pad drivers off. Four-state tests also exercise unknown required bits. Hardware cannot reliably detect floating or metastable inputs.

## Startup and clock loss

The [controller](../../rtl/FramePllControl.sv) starts in the board domain. BP and multiplier modes both supply two complete REFCLK periods before EN. BP uses a safe internal tuple `32,0,3` and selects the macro bypass pin. Direct mode skips PLL startup. Supplies remain connected when EN and REFCLK are disabled.

The macro has no LOCK output and specifies 15 µs typical startup only. After EN, the controller waits 1024 board cycles (20.48 µs) and checks activity with a cross-domain request and acknowledgment. The gate opens in a low phase. The slot receives at least two rising edges under reset before reset and IO isolation release. After 32 board cycles without a response the fault latches. Isolation works even on a high stall. The gate closes when the clock returns low.

Activity detection relies on the board clock. It cannot guarantee frequency accuracy, lock or worst-case acquisition time. The vendor model may continue oscillating after a reference loss. Tests inject a stall before gating.

## Integration and validation

`make setup` installs the pinned Kit and invokes `make pll-setup`. Set `ICS55_PLL_ROOT` for local upstream views. `make pll-verify` checks the [manifest](../../technology/cx55/pll.sha256). An assembly with a single user slot looks like this.

```json
{"reference": false, "macros": [{"slot": 42, "rtl_export": "exports/user.tar"}]}
```

```sh
make integrate
make regression
make kit-test
make tapeout-export TAPEOUT_OUTPUT=build/handoff-200 PLL_TIMING=32,0,2
make ecc-drc ECC_RUN=user-200 PLL_TIMING=32,0,2
make ecc-audit ECC_RUN=user-200
```

`REFERENCE_PLL=1` requires slot 0 and configures reference firmware, the SoC package and [reference simulation](../../reference/docs/verilator.en.md) for 100 MHz. The default is 50 MHz. Physical pins still select the actual mode. Only these two reference firmware configurations are tested. Adapt firmware and peripherals for other rates. `make reference-test` and `make reference-test REFERENCE_PLL=1` cover boot, UART, GPIO and PSRAM.

`make user-pll-test` sweeps all 8192 reset words through process pads for decode, measures all 148 multiplier periods and checks reset sequencing, pad ownership, invalid inputs and clock loss. `make kit-test` exercises one template export at multiple rates and in repeated slots. `make pll-test` adds the controller, high and low stalls, restart, interrupted startup and reference XIP. Full regression always runs PLL tests.

## Backend scope

`PLL_TIMING` sets only the CKOUT1 constraint in the [handoff SDC](tapeout.md) and [ECC](ecc.md). The default `32,0,3` gives 10 ns. Use `bp` for 40 ns or pass a valid `N,SELECT,OD`. The board root stays at 20 ns. The portable SDC also describes REFCLK divide-by-two. Check timing, IO budgets and CDC separately per operating mode. A constraint leaves pad settings and user exports unchanged.

Simulation uses the original behavioral model. Synthesis uses an explicit blackbox. ECC placement targets 0.55 density by default. Override with `ECC_PLACEMENT_DENSITY` greater than 0 and at most 1. Choose a new `ECC_RUN` when inputs change. The macro LEF measures 200 µm × 120 µm. MAX/WCL, TYP and MIN/ML use max, typ and min Liberty views without internal timing arcs. Abstract experiments map AVDD, DVDD and DVDD_DRV to VDD and AVSS, DVSS and DVSS_DRV to VSS. Analog supply design remains open.

`filled_def_with_abstract_pll` in `drc-summary.json` covers synthesized instance count, placement, pin associations, connectivity and ECC checks on the filled DEF. The upstream bundle lacks PLL GDS, so `gds_verified=false`. Internal geometry, timing closure, analog performance and foundry signoff are outside scope. Exclude downloaded views and model-bearing handoffs from public releases pending licensing review.

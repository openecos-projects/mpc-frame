# ICsprout55 logical handoff

[中文说明](../cn/tapeout.md)

Every handoff includes the [shared PLL](pll.md) model, explicit blackbox, LEF, Liberty, constraints and provenance. The lock records the target in `pll.timing` and reference firmware frequency in `reference_hz`.

The [management ROM](control-plane.md) uses `management/control.romcode`. The portable `models/FrameRomModel.sv` in `simulation.f` embeds this image. The ROM definition in `synthesis.f` is `checks/FrameRomBlackbox.sv`. The `management.rom` entry of `tapeout.lock.json` identifies the cell, instance, configuration and firmware SHA-256. Link matching compiler views separately for [ECC implementation](ecc.md). User submissions must remain free of external initialization files.

Only `simulation.f` loads `pll/verilog/PLL_TOP.behavioral.v` and `rtl/FramePllSim.sv`. In the lock, `pll.simulation_model` names the model, `pll.multiply_mhz` lists seven frequencies and `pll.supplies=unconnected` reserves six supply pins for integration.

In `tapeout.lock.json`, `interface` is `mpc109-v1` and `management` records CPU provenance, configuration pins, UART rate and word size. `io_pad_by_bit[n]` identifies the [physical pad](io-map.md) for each user bit. The management/ directory contains firmware source, the [host tool](control-plane.md) and licensing information.

FrameTop exposes 123 signal pins. Daily integration uses logical pins and a lightweight slot 0 placeholder. The handoff enables `FRAME_CX55` and includes the real SoC when reference is enabled. Use the same `ASSEMBLY=...` for integration and export. The default destination is `dist/tapeout/`. Existing handoffs are protected from overwrite.

`make tapeout-export` reruns assembly lint and supplied boundary tests on the current inputs. Failure prevents publication. The `validation` section in `tapeout.lock.json` records the Verilator version and assembly lint result. Look up each slot's `artifact` digest in `validation.artifacts` to find its status, test names and tested views. The digest covers tests, design views and dependency hashes. The status `passed` covers the supplied tests. A `structural_only` entry has no functional tests. The handoff README lists these slots. Reference firmware, process pads and physical implementation have [separate checks](verification.md).

```sh
make integrate
make technology-test
make tapeout-export
make tapeout-export TAPEOUT_OUTPUT=build/another-handoff
verilator --lint-only --timing --timescale 1ns/1ps --top-module FrameTop -F dist/tapeout/elaboration.f
```

## Process bindings

The models come from [ICsprout55 525ac377](https://github.com/openecos-projects/icsprout55-pdk/tree/525ac37736bc43223259d853e20314f5bf60fe33). [provenance.json](../../technology/cx55/provenance.json) records the commit, source paths, license and SHA-256 hashes. Export checks the four original files and the configured functional library.

| Signal | Cell and configuration |
| --- | --- |
| clock | POSCXFR with E=1, XIN at the pin, XC driving the internal clock and XOUT open |
| reset, slot_sel[4:0], pll_en, pll_cfg[2:0], mgmt_en, mgmt_rx | PDISDU with IE=1 and ST, PU, PD low |
| mgmt_tx | PDBSDU with OE tied high, idle high |
| user_io[108:0] | PDBSDU with the selected OE, IE=1 for readback, ST, PU, PD low and S2..S0=011 |
| Each occupied clock | CKGTX1_9TSVT with CK, E, Q for source, enable and gated clock, TE=0 |

The default `ics55-9t-basic` dependency combines signal-only 9THVT, 9TLVT and 9TSVT models. The functional view removes specify timing checks and connects their delayed_* inputs to the corresponding pins at zero delay. Internally inverted signals remain intact. Only identical UDP definitions merge. Netlists must match the cell interfaces and any declared library hashes.

`make technology-test` runs the User Kit in an isolated directory to export RTL and simulate a 9T flip-flop and inverter netlist. It compares functional library digests, imports the package into slots 1 and 31, then checks RTL, gates and the relocated handoff. Assembly elaborates the direct `dut` instance in each test top and verifies the declared module. Standalone netlists without tests receive structural checks only.

## Contents and use

| File | Purpose |
| --- | --- |
| synthesis.f | Frame RTL, hard macro blackboxes and selected RTL macros. Link real timing libraries in the backend |
| simulation.f | Actual logical views, IO models and functional standard cells. Requires four-state UDP and MOS switch support |
| elaboration.f | Structural lint using process port blackboxes |
| rtl/, macros/, reference/ | Frame, macros and optional SoC. Export regenerates soc_pkg.sv from memory.yml. Flash and PSRAM connect to external pins |
| models/ | Functional models, original IO model and license. original/ retains three unmodified cell files for provenance |
| constraints/ | FrameTop.sdc timing template and preserve_macros.tcl |
| tapeout.lock.json, provenance.json | Slots, views, model sources and file hashes |

Paths are relative to the handoff. Run Icarus from there with `-g2012 -gno-assertions -f simulation.f` and a testbench for reference. Simulation views under checks/ name the PLIC generate index explicitly and isolate the RCU test clock bit in a separate variable. When reset is settling and the divider select is unknown, the RCU simulation view keeps the default divider. Unknown codes after reset still trigger the diagnostic. Synthesis uses the originals. Icarus skips concurrent assertions. Procedural checks remain active. See the [verification guide](verification.md).

`make technology-test` relocates two handoffs and removes the input sources. The netlist case exercises two slots, an empty slot, clock isolation, a flip-flop, two inverter variants, pad readback, contention and release. Reference checks the PSRAM decode separately and observes reset isolation, UART idle and the first SPI read at package pins. Full software regression uses Verilator with logical pins. Four-state coverage excludes full firmware boot and exhaustive cell testing.

## Backend responsibilities

The [ECC backend](ecc.md) uses board timing inputs. The following guidance applies to the logical handoff and its separate SDC template.

Source `constraints/preserve_macros.tcl` after read/link and before compile. Check macro instances, LEF, Liberty and Verilog pin directions, drive settings and clock propagation. Protect package-to-pad nets, use real tie cells and check their fanout. The backend owns power, physical macro data, placement, routing and signoff.

The SDC sets 20 ns on the board clock, 40 ns on REFCLK and a default 10 ns on CKOUT1. Set `PLL_TIMING` to change the output target. Maximum IO delays are 2 ns for inputs and 1 ns for outputs. Set `FRAME_INPUT_MAX_NS`, `FRAME_OUTPUT_MAX_NS`, `FRAME_IO_MIN_NS`, `FRAME_INPUT_TRANSITION_NS` and `FRAME_OUTPUT_LOAD_PF` for the board. Time rising-edge reset release against the actual gated clock. The template leaves reset, CDC and payload paths enabled. Independently reload the netlist, constraints and parasitics. Review RC units, unconstrained endpoints, setup, hold, IO/OE and electrical limits. [Mux PPA](mux-ppa.md) covers only the local combinational block.

The handoff includes original process models. It also includes PLL behavioral and blackbox models, LEF, Liberty and upstream documentation. Check redistribution permissions for these files. The [PLL license](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L7) is pending. Exclude generated handoffs, downloaded PLL views and ECC workspaces from public releases.

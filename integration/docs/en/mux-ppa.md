# IO mux PPA

[中文说明](../cn/mux-ppa.md)

Measure the standalone 66-bit data and 66-bit output-enable paths of `DesignIoMux`. FrameTop passes a constant `DESIGN_PRESENT` mask. Up to four occupied slots use a one-hot predecode. Larger assemblies use per-slot comparisons. The selector remains combinational. The threshold is a design choice based on the examples below. Evaluate other occupancies separately.

## Setup and execution

Install the 9TSVT BASIC NLDM release in [this ICsprout55 mainline checkout](https://github.com/openecos-projects/icsprout55-pdk/tree/525ac37736bc43223259d853e20314f5bf60fe33) and set `ICS55_PDK_ROOT` to its root. The script checks the digest of `sha256/release-files.sha256` and all five Liberty files. Use Python 3.11 or newer, Yosys with slang and ABC, and OpenSTA. Set `YOSYS` and `OPENSTA` to select executables. The tested versions are Yosys 0.60 and OpenSTA 2.6.0.

```sh
# ICS55_PDK_ROOT, YOSYS and OPENSTA are environment variables
make mux-ppa
```

The script writes the wrapper, mapping script, netlist, timing and power logs under `build/mux-ppa/current/`. The `summary.json` file records tool versions, input hashes and results by corner. For another implementation use `python3 integration/scripts/mux_ppa.py --label trial --rtl path/to/DesignIoMux.sv`. Add `--legacy` for an input without DESIGN_PRESENT. Reusing a label updates that local result.

| Case | Slots with independent inputs |
| --- | --- |
| single | 0 |
| sparse | 0, 1, 63, 127 |
| full | 0 through 127 |

## Scope

Empty data and OE inputs are tied low. Each case maps once at TT 1.2 V 25 °C. Analyze that netlist at TT and at SS 1.08 V and FF 1.32 V, each at −40 °C and 125 °C. Constraints use a 10 ns virtual period, 2 ns input delay, 1 ns output delay, BUFX4_9TSVT driver and 10 fF load.

`slack_ns` includes selection, data and OE. `payload_slack_ns` covers only data and OE. Negative slack or maximum slew or capacitance violations fail the command. Area is in µm². Power in watts uses vectorless input activity 0.1 and duty 0.5. This estimate excludes measured switching, wire RC, clock trees, hold timing, pads and the full SoC. Rerun `make regression technology-test` for integration changes. The backend checks whole-chip timing independently.

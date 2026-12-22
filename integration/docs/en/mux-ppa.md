# ECC evaluation of the IO mux

[中文说明](../cn/mux-ppa.md)

`DesignIoMux` selects 66 data and 66 output-enable bits from 128 slots. FrameTop passes a constant `DESIGN_PRESENT` mask. Up to four occupied slots use one-hot predecode. Larger assemblies use per-slot comparisons. The paths are combinational.

Prepare the [ECC environment](ecc.md). Each case and corner gets a separate ECC `syn_sta` project using `ecc check`, `ecc run` and `ecc status`. ECC independently maps and times each case with 9T SVT, LVT and HVT libraries for the chosen operating condition. Netlists can differ between corners.

```sh
make mux-ppa MUX_LABEL=trial01
```

The default label is `reference`. To evaluate another implementation use `python3 integration/scripts/mux_ppa.py --label trial02 --rtl path/to/DesignIoMux.sv`. Add `--legacy` for a module without a mask parameter. Use a fresh label to preserve earlier results.

| Case | Slots with independent data and OE inputs |
| --- | --- |
| single | 0 |
| sparse | 0, 1, 63, 127 |
| full | All 128 slots |

Unused inputs are tied low. The five corners are SS 1.08 V at 125 °C and −40 °C, TT 1.20 V at 25 °C and FF 1.32 V at −40 °C and 125 °C. The [timing inputs](../../backend/mux.toml) declare a separate budget clock with a 10 ns period, maximum input and output delays of 2 ns and 1 ns, zero minimum delays and a 10 fF output load. Explicit setup and hold constraints use one and zero cycles respectively. ECC includes clock uncertainty. Short combinational interface paths may violate this hold budget.

Each run reads the RTL and timing constraints once and builds one wrapper per case. The 15 projects use the same input snapshot. Edits during the run take effect on the next run.

Inspect `build/ecc/mux/<label>/summary.json` and each case and corner's `impl/`. Metrics include mapped area in µm², cell count, netlist digest, setup and hold slack in ns and counts of capacitance, fanout and transition violations. Missing STA, invalid single-cycle timing, negative slack or electrical violations fail the command. The runner saves results incrementally. A complete run has 15 entries. The measurement excludes routed RC, pads and measured switching. ECC synthesis STA supplies no power result. For whole-chip power use ECC power_analysis in the physical flow.

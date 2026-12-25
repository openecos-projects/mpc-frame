# Reference Design

[中文说明](../cn/reference-design.md)

`REFERENCE_PLL=1` prepares 100 MHz firmware and simulation stimulus for slot 0. The default is 50 MHz. Match the [shared PLL settings](pll.md) to the firmware when selecting slot 0 on hardware.

The table covers 61 GPIOs and serial peripherals. Select slot 0 with `slot_sel=0` or the [management UART](control-plane.md). Management and reference UARTs use separate pins. GPIO1[31:29] stay internal with inputs tied low.

`integration/reference/` contains the SoC reference design shipped with `mpc-frame`.

## Project boundary

- `integration/rtl/FrameTop.sv` is the chip top.
- Design 0 connects the reference SoC through `integration/rtl/ReferenceDesign0.sv`.
- `integration/reference/` remains a distinct source boundary but is committed directly,
  not as a Git submodule.
- It retains `config/`, `hw/`, `dv/`, `sw/`, `scripts/`, and `docs/` layers.
- Trimming, replacement, and feature verification should remain within that tree.
- The active design contains NPC core 0, UART0, two GPIO groups, one SPI Flash,
  and one QSPI PSRAM.
- UART pins are independent of GPIO:

  | IO | Function |
  | --- | --- |
  | `user_io[6:0]` | GPIO1[28:22] |
  | `user_io[7]` | UART0 RX |
  | `user_io[8]` | UART0 TX |
  | `user_io[9]` | SPI Flash SCK |
  | `user_io[10]` | SPI Flash CS_n |
  | `user_io[11]` | SPI Flash MOSI |
  | `user_io[12]` | SPI Flash MISO |
  | `user_io[13]` | QSPI PSRAM SCK |
  | `user_io[14]` | QSPI PSRAM CS_n |
  | `user_io[18:15]` | QSPI PSRAM DQ[3:0] |
  | `user_io[50:19]` | GPIO0[31:0] |
  | `user_io[72:51]` | GPIO1[21:0] |
  | `user_io[108:73]` | High impedance in slot 0 |

These assignments are specific to slot 0. See [board pins](io-map.md) for the independent configuration ports.

## Reference entry points

```sh
make lint
make reference-test REFERENCE_TEST=boot
make reference-test
make regression
```

Maintainer reference regression waits for completion by default. Use
`REFERENCE_TEST=<name>` to isolate one case, or set
`REFERENCE_TIMEOUT=<seconds>` only for diagnostic runs.

`FrameTop` is the official simulation top. `FrameReferenceSoC` is its fixed
design 0 implementation; the reference tree has no separate simulation top.
`integration/reference/tests.json` lists the reference regressions. Peripheral models
and the C++ harness remain under `integration/reference/dv/verilator`; the root runner
only selects tests and manages logs and waveforms.

## Import policy

Maintain reference sources in this repository. Commit matching source, file lists,
documentation, and tests, then run make reference-test. Exclude Git metadata and
build outputs when importing external source updates.

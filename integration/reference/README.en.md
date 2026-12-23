# FRAME Reference SoC

[中文说明](README.md)

This directory contains the fixed reference sources used by design 0 in
`FrameTop`.

Retained blocks:

- NPC core 0
- UART16550 UART0
- two GPIO groups with 32 and 29 bonded bits, respectively. See the [runtime mapping](../docs/en/reference-design.md)
- SPI Flash XIP controller and simulation model
- one 8 MiB QSPI PSRAM controller and simulation model
- RCU, CLINT, and PLIC required by the CPU

The official simulation entry is the repository-root `FrameTop`:

```sh
make reference-verilate
make reference-test
```

Flash and PSRAM models are enabled only with `FRAME_SIM_MODELS`. Tapeout RTL
exposes physical memory pins through `FrameTop.user_io` and contains no
behavioral memory model.

All four cases use source-built firmware and require an RV32IM cross toolchain. The default uses accelerated memory paths. See [simulation](docs/verilator.en.md) for serial controller and UART settings.

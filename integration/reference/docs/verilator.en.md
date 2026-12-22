# Verilator

[中文说明](verilator.md)

The simulation wrapper `dv/verilator/FrameReferenceSim.sv` instantiates `FrameTop` and exposes slot 0 reset and pad drive state for observation. Synthesis and physical handoff use `FrameTop` directly. The reference filelist is `hw/filelist/frame.f` and the C++ harness is `dv/verilator/csrc/sim_main.cpp`.

```sh
make reference-verilate
make reference-sim
make reference-test
make reference-test REFERENCE_TEST=uart
make reference-test REFERENCE_TEST=psram FAST_PSRAM=0 FAST_FLASH=0
```

Run from the repository root. Use an RV32IM-capable `riscv64-unknown-elf-` toolchain or override `CROSS_COMPILE`. The simulator reads simulation.f and assembly.lock.json from the selected `ASSEMBLY_OUTPUT` and requires `reference=true`. The four tests build firmware from source, each with a 3,000,000-cycle limit. By default `reference-sim` builds hello and waits for `done!`. For a custom image pass `REFERENCE_IMAGE` and the appropriate `UART_STOP_TEXT` or `GPIO_EXPECT`. All configured conditions must match. Early exit, timeout, a UART failure marker or a framing error fails the run.

`GPIO_EXPECT` matches at most one entry per rising edge, after slot 0 leaves reset and the design drives every masked bit. Set `GPIO_EXPECT_MASK` (default `0xf`) to the output bits you expect to read back. An empty mask, bits beyond GPIO[53:0] or any overlap with `GPIO_DRIVE` are errors. The boot regression uses a self-looping image that never writes GPIO to check single and repeated zero expectations during reset and while pins are undriven.

The default board clock is 50 MHz with a target of 115200 baud, 8N1. The nearest integer divisor is 27, giving 432 clocks per bit. The harness computes its own nominal sample interval, injects RX on user_io[7] and decodes TX from user_io[8] for acceptance. One simulation tick represents half a clock cycle. Measure board time in cycles using the board frequency.

`FAST_FLASH=1` and `FAST_PSRAM=1` enable the accelerated paths by default. Set either to 0 for serial SPI or QSPI. Verilator uses logical pins and internal device models. See the [logical handoff](../../docs/en/tapeout.md) for process pad verification.

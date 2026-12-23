# Verilator

[中文说明](verilator.md)

The simulation wrapper `dv/verilator/FrameReferenceSim.sv` instantiates `FrameTop` and exposes the gated clock, reset and pad drive state of slot 0 for observation. Synthesis and physical handoff use `FrameTop` directly. The reference filelist is `hw/filelist/frame.f` and the C++ harness is `dv/verilator/csrc/sim_main.cpp`.

```sh
make reference-verilate
make reference-sim
make reference-test
make reference-test REFERENCE_TEST=uart
make reference-kit-test REFERENCE_PLL=1
make reference-test REFERENCE_TEST=psram FAST_PSRAM=0 FAST_FLASH=0
```

Run from the repository root. Use an RV32IM-capable `riscv64-unknown-elf-` toolchain or override `CROSS_COMPILE`. The simulator reads simulation.f and assembly.lock.json from the selected `ASSEMBLY_OUTPUT` and requires `reference=true`. The four tests build firmware from source, each with a 3,000,000-cycle limit. By default `reference-sim` builds hello and waits for `done!`. For a custom image pass `REFERENCE_IMAGE` and the appropriate `UART_STOP_TEXT` or `GPIO_EXPECT`. All configured conditions must match. Early exit, timeout, a UART failure marker or a framing error fails the run.

`FrameReferenceSim` keeps board data, enables and resolved pad values separate. The board drives slot and clock straps after the first board cycle and releases them at reset deassertion. Each evaluation checks contention and board input readback. `make reference-kit-test` places a temporary export of the pinned template in slot 42 and runs the four slot 0 firmware tests to detect interference from inactive user logic.

GPIO[53:0] map to user_io[72:19] and GPIO[60:54] map to user_io[6:0]. Slot and clock selection take priority in reset. Apply GPIO stimulus to shared pins only after release. The GPIO firmware checks inputs and outputs on GPIO1[28:22].

`GPIO_EXPECT` matches at most one entry per rising edge of the slot 0 clock, after slot 0 leaves reset and the design drives every masked bit. Set `GPIO_EXPECT_MASK` (default `0xf`) to the output bits you expect to read back. An empty mask, bits beyond GPIO[60:0] or any overlap with `GPIO_DRIVE` are errors. The boot regression uses a self-looping image that never writes GPIO to check single and repeated zero expectations during reset and while pins are undriven.

The default board clock is 50 MHz with a target of 115200 baud, 8N1. The nearest integer divisor is 27, giving 432 clocks per bit. The harness computes its own nominal sample interval, injects RX on user_io[7] and decodes TX from user_io[8] for acceptance. With `REFERENCE_PLL=1` the harness drives [shared PLL straps](../../docs/en/pll.md) `0x1103` during reset and returns those pins to GPIO on release. The firmware uses divisor 54 for 864 cycles per bit at 100 MHz. Each tick is 1 ps. Timeouts and RX start use board cycles. The harness processes timed events between board edges, keeps board drives stable through evaluation and checks the slot clock period.

`FAST_FLASH=1` and `FAST_PSRAM=1` enable the accelerated paths by default. Set either to 0 for serial SPI or QSPI. Verilator uses logical pins and internal device models. See the [logical handoff](../../docs/en/tapeout.md) for process pad verification.

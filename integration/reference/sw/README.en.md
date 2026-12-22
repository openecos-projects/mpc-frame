# Reference firmware

[中文说明](README.md)

`sw/ecos/` contains the reference BSP, UART/GPIO drivers, and hello, uart_poll, gpio, and psram programs. Builds use repository sources and a RISC-V toolchain without an external SDK.

## Build

Run from the main repository root:

```sh
make -C integration/reference/sw info
make -C integration/reference/sw list
make -C integration/reference/sw APP=hello CROSS_COMPILE=riscv64-unknown-elf-
```

The default ISA is `-march=rv32im -mabi=ilp32`. `sw/ecos.mk` configures tools; `sw/Makefile` selects the app, drivers, startup code, and linker script. LINK_TARGET accepts xip or mem and defaults to xip.

`sw/ecos/board.h` defines board addresses. `sw/ecos/start.S` and `sw/ecos/sections.lds` provide shared startup and linking code, which an application can override with files of the same name.

## Outputs and regression

Generated ELF, BIN, disassembly, map, and configuration headers go to `integration/reference/build/sw/mpc-soc/<app>/`. Simulation consumes raw .bin files, not ELF containers.

Root `make reference-test` builds hello, uart_poll, gpio and psram from source using `integration/reference/tests.json`. The common linker script defaults to 64 KiB flash and 8192 KiB RAM, limited by the 16 MiB XIP window and the single 8 MiB PSRAM. Changing link target, memory capacity, baud, drivers or compiler flags updates the configuration. The compiler tracks C and assembly header dependencies. The mem target assumes preloaded RAM. Hardware reset still enters Flash.

```sh
make reference-test REFERENCE_TEST=psram
make reference-sim REFERENCE_IMAGE="$(pwd)/integration/reference/build/sw/mpc-soc/hello/hello.bin"
```

The root Makefile accepts relative REFERENCE_IMAGE paths. See the [PSRAM test](../docs/testcase-psram.en.md).

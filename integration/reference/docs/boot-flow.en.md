# Boot Flow

[中文说明](boot-flow.md)

Verilator reads a raw image through `+bootrom=<path>`. All four tests build firmware from source under `build/sw/<board>/<app>/`. NPC resets to the Flash base at `0x30000000`. The soc_pkg.sv generator rejects boot addresses and Flash or PSRAM windows inconsistent with the RTL.

## Flow

1. After reset, the CPU fetches from the SoC boot address through SPI Flash.
2. The harness receives the raw Flash image path through `+bootrom=<path>`.
3. The accelerated path reads the image directly. Set `FAST_FLASH=0` to exercise the SPI controller and device model.
4. `sw/ecos/start.S` initializes the stack, clears `.bss`, and calls `main`.
5. Platform drivers use the board-package headers under `sw/ecos/`.

Use a `.bin` image. Passing an ELF makes the model treat ELF container bytes as
raw Flash contents.

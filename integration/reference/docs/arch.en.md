# Architecture

[中文说明](arch.md)

The reference SoC occupies FrameTop design 0 through `integration/rtl/ReferenceDesign0.sv`. Paths below are relative to `integration/reference/`.

## Source layout

- `hw/soc/top/frame_reference_top.sv` defines the UART, GPIO, Flash, and PSRAM boundary of `FrameReferenceSoC`.
- `hw/soc/top/asic_top.v` contains the SoC bus and controller implementation.
- `hw/ip/` contains the NPC, peripheral RTL, and external memory simulation models. SPI uses `hw/ip/spi/legacy_apb/rtl/`.
- `hw/common/` contains shared RTL utilities and interface headers.
- `hw/filelist/verilator.f` lists reference sources; `hw/filelist/frame.f` connects them to FrameTop simulation.
- `dv/verilator/` contains the build entry and C++ simulation harness.
- `sw/` contains the BSP, firmware build entry, four test templates and archived images.

## Configuration and updates

`scripts/gen_soc_pkg.py` reads `config/memory.yml` to produce `build/generated/soc_pkg.sv`. C addresses are maintained separately in `sw/ecos/board.h`; update both sides when changing the memory map. The tool does not generate C headers.

Update `hw/filelist/verilator.f` when adding or renaming RTL. Frame interface changes also require corresponding updates to `hw/filelist/frame.f` and the reference adapter. `tests.json` is the reference regression manifest, defining input images, firmware build parameters, and simulation pass conditions.

Run `make reference-test` from the main repository. Generated outputs stay in `integration/reference/build/` and are excluded from Git.

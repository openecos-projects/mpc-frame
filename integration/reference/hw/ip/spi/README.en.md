# SPI Flash controller

[中文说明](README.md)

The reference SoC uses the implementation in `legacy_apb/rtl/`. [spi_top_apb.v](legacy_apb/rtl/spi_top_apb.v) adapts APB accesses to the spi_top register interface and exposes SCK, chip selects, MOSI, MISO, and an interrupt. FrameReferenceSoC connects one external SPI Flash.

Simulation uses the FAST_FLASH behavioral path to accelerate Flash accesses. Implementation uses the SPI controller. Register and transfer behavior is defined by the sources in `legacy_apb/rtl/`; accompanying documentation is [spi.pdf](legacy_apb/doc/spi.pdf).

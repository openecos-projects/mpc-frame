# SPI Flash 控制器

[English](README.en.md)

参考 SoC 使用 `legacy_apb/rtl/` 中的 SPI 实现。[spi_top_apb.v](legacy_apb/rtl/spi_top_apb.v) 将 APB 访问接到 spi_top 的寄存器接口，并提供 SCK、片选、MOSI、MISO 和中断信号。FrameReferenceSoC 向外连接一颗 SPI Flash。

仿真中 FAST_FLASH 使用行为路径加快 Flash 访问；正式逻辑使用 SPI 控制器。寄存器和传输行为以 `legacy_apb/rtl/` 下的源码为准，随附资料为 [spi.pdf](legacy_apb/doc/spi.pdf)。

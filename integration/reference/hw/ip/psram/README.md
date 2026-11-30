# PSRAM 仿真模型

[English](README.en.md)

`model/esp_psram64h/` 保存外部 PSRAM 器件模型。参考设计连接一颗 8 MiB 器件，由 FRAME_SIM_MODELS 控制是否加入仿真。

SoC 侧控制器保存在 [asic_top.v](../../soc/top/asic_top.v)，对外边界由 [frame_reference_top.sv](../../soc/top/frame_reference_top.sv) 提供。本目录不提供独立 APB PSRAM 控制器或寄存器驱动。

功能验证见 [PSRAM 测试说明](../../../docs/testcase-psram.md)。

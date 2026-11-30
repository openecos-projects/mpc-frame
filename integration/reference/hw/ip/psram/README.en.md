# PSRAM simulation models

[中文说明](README.md)

`model/esp_psram64h/` contains external PSRAM device models. The reference connects one 8 MiB device, included in simulation through FRAME_SIM_MODELS.

The SoC controller is in [asic_top.v](../../soc/top/asic_top.v), with its external boundary in [frame_reference_top.sv](../../soc/top/frame_reference_top.sv). This directory does not contain a standalone APB PSRAM controller or register driver.

See the [PSRAM regression](../../../docs/testcase-psram.en.md).

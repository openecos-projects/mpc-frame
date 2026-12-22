# 架构说明

[English](arch.en.md)

参考 SoC 作为 FrameTop 的 design 0，由 `integration/rtl/ReferenceDesign0.sv` 接入。本文中的路径相对 `integration/reference/`。

## 源码组织

- `hw/soc/top/frame_reference_top.sv` 定义 `FrameReferenceSoC` 的 UART、GPIO、Flash 和 PSRAM 边界。
- `hw/soc/top/asic_top.v` 保存 SoC 总线和控制器实现。
- `hw/ip/` 保存 NPC、外设 RTL 和外部存储器仿真模型；SPI 使用 `hw/ip/spi/legacy_apb/rtl/`。
- `hw/common/` 保存共享 RTL 工具和接口头文件。
- `hw/filelist/verilator.f` 列出参考 SoC 源文件，`hw/filelist/frame.f` 将其接入 FrameTop 仿真。
- `dv/verilator/` 保存构建入口和 C++ 仿真 harness。
- `sw/` 保存 BSP、软件构建入口、四个测试模板及存档镜像。

## 配置与更新

`config/memory.yml` 由 `scripts/gen_soc_pkg.py` 读取，生成 `build/generated/soc_pkg.sv`。C 侧地址定义在 `sw/ecos/board.h` 中独立维护；修改内存映射时必须同步两侧，工具不会自动生成 C 头文件。

新增或重命名 RTL 时更新 `hw/filelist/verilator.f`；框架接口变化同时更新 `hw/filelist/frame.f` 和 reference 适配层。`tests.json` 是参考回归清单，声明输入镜像、软件构建参数和仿真通过条件。

在主仓库运行 `make reference-test` 验证参考设计。构建产物均位于 `integration/reference/build/`，不提交到 Git。

# 参考设计

[English](../en/reference-design.md)

`REFERENCE_PLL=1` 为槽位 0 生成 100 MHz 固件和仿真激励，缺省为 50 MHz。实际工作频率由复位时的[共享 PLL 引脚](pll.md)决定，运行参考固件时请匹配配置。

下表列出运行时功能，共引出 61 位 GPIO。复位时板端用 `user_io[6:0]` 选择槽位 0，`user_io[72:60]` 设置时钟，释放时交回两组引脚。GPIO1[31:29] 未引出，输入固定为零。[板级交接](io-map.md)适用于重复复位。

`integration/reference/` 是 `mpc-frame` 当前附带的 SoC 参考设计。

## 工程边界

- `integration/rtl/FrameTop.sv` 是 mpc-frame 的默认芯片总顶层。
- 设计 0 通过 `integration/rtl/ReferenceDesign0.sv` 接入参考 SoC。
- `integration/reference/` 保持独立的参考 SoC 工程边界，但作为当前仓库的固定源码目录直接维护，不使用 git submodule。
- 参考设计保留完整的 `config/`、`hw/`、`dv/`、`sw/`、`scripts/` 和 `docs/` 分层。
- 后续裁剪、替换和功能验证优先在 `integration/reference/` 内进行。
- 参考设计只启用 core 0（NPC）、一组 UART0、两组 GPIO、一颗 SPI Flash 和一颗 QSPI PSRAM。
- 参考设计使用独立 UART IO，不与 GPIO 复用：

  | IO | 功能 |
  | --- | --- |
  | `user_io[6:0]` | GPIO1[28:22] |
  | `user_io[7]` | UART0 RX |
  | `user_io[8]` | UART0 TX |
  | `user_io[9]` | SPI Flash SCK |
  | `user_io[10]` | SPI Flash CS_n |
  | `user_io[11]` | SPI Flash MOSI |
  | `user_io[12]` | SPI Flash MISO |
  | `user_io[13]` | QSPI PSRAM SCK |
  | `user_io[14]` | QSPI PSRAM CS_n |
  | `user_io[18:15]` | QSPI PSRAM DQ[3:0] |
  | `user_io[50:19]` | GPIO0[31:0] |
  | `user_io[72:51]` | GPIO1[21:0] |

- frame 的通用顶层接口仍为 `clock`、`reset` 和 `user_io`；上述映射是 design 0 参考设计的固定 IO 约定。

## 参考设计入口

frame 工程的基础入口为：

```sh
make lint
make reference-test REFERENCE_TEST=boot
make reference-test
make regression
```

维护者 reference 回归默认一直等待完成。可以使用 `REFERENCE_TEST=<name>` 单独
运行某个 case；只有诊断时才设置 `REFERENCE_TIMEOUT=<seconds>`。

`FrameTop` 是工程的正式仿真 top；`FrameReferenceSoC` 是其中 design 0 使用的固定参考实现。reference 内部不再保留独立仿真顶层。

reference 的回归项目由 `integration/reference/tests.json` 描述，外设模型和 C++ harness 继续归 `integration/reference/dv/verilator` 管理。根回归调度器只负责测试选择、日志和波形路径。

## 导入策略

参考设计源码在本仓库内维护；更新时提交相关源码、filelist、文档和测试，运行 make reference-test。外部源码导入不包含其 Git 元数据或构建输出。

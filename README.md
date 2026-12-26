# MPC Frame 开发者工作区

[English](README.en.md)

本仓库面向集成方，负责批量检查用户提交、组装 FrameTop 并导出逻辑交付包。框架与用户宏分别进行后端实现，物理视图及版图合并由集成方管理。用户请从 [mpc-user-kit](https://github.com/openecos-projects/mpc-user-kit) 开始，参阅[用户文档](https://openecos-projects.github.io/mpc-user-kit/)。

```sh
make setup
# 在 integration/assembly.json 中指定用户包、网表和槽位
make preflight
make integrate
make tapeout-export
```

`make setup` 从相邻的 `../mpc-user-kit` 仓库或 GitHub 安装[固定提交](integration/mk/common.mk)。请准备 Python 3.12 和 Verilator 5.050。用户可统一使用 `MacroTop`。预检逐份检查提交，集成方在联合组装前统一处理命名。导出时重新执行 lint 和随包测试，验证范围见 [CX55 顶层交付](integration/docs/cn/tapeout.md)。

管理核通过 50 MHz 板钟读取一颗 256×32 位同步 ROM。公开仿真使用固件生成的功能模型，可直接运行 `make management-rom-test`。使用 ECC 前按[管理核 ROM 配置](integration/docs/cn/ecc.md)准备匹配的编译器产物。

准备好 [ECC 和 ICsprout55 环境](integration/docs/cn/ecc.md)后，运行 `make ecc-drc ECC_RUN=chip-drc` 可从综合做到填充后 DEF 的内置 DRC。查看 `build/ecc/chip-drc/drc-summary.json` 获取检查结果及版图路径。

SoC 固定集成一颗[共享 PLL](integration/docs/cn/pll.md)，`make setup` 校验模型。用户只接 `clock`。板端使用 [9 根独立配置引脚](integration/docs/cn/io-map.md)。`slot_sel[4:0]` 选择槽位，`pll_en` 和 `pll_cfg[2:0]` 选择 50 MHz 直通、BP 25 MHz 或 100–400 MHz 七档倍频（步进 50 MHz）。`mgmt_en=1` 允许[独立 UART 管理核](integration/docs/cn/control-plane.md)优先接管，拉低即可通过硬件回退。109 位用户 IO 始终专用，合计 123 根信号引脚。`REFERENCE_PLL=1` 让参考固件与仿真使用 100 MHz。

运行 `make integrate` 后可在 `build/assembly/pll/verilog/PLL_TOP.behavioral.v` 查看原版 PLL 模型。[仿真适配器](integration/rtl/FramePllSim.sv)仅供功能仿真。芯片侧六个 PLL 电源端留空，待统一接入电源网络。

默认组装仅启用槽 0 的参考 SoC，`macros` 为空。5 位 `slot_sel` 选择槽 0–31，槽 1–31 全部可供用户设计使用。管理核直接实例化在 `FrameTop`，不占任何槽位。硬接线启动参考设计时，`slot_sel=0`，`mgmt_en=0`，`pll_en=0`。

```text
integration/
  assembly.json          宏输入、槽位和可选视图
  libraries.json         工艺功能模型及默认依赖
  backend/               ECC 工程、时序和 IO 环配置
  rtl/                   FrameTop、时钟复位和 IO 控制
  management/            管理核固件和 UART 主机脚本
  scripts/               集成、流片导出与回归工具
  tests/                 框架和宏包兼容性测试
  reference/             reference SoC 与软件回归
  technology/            IO、标准单元模型与后端约束
  docs/                  开发者双语文档
scripts/                 源码检查、文档检查和清理工具
build/                   可重建的组装缓存和测试结果（不提交）
dist/                    顶层交付包（不提交）
```

运行 `make` 查看命令。`make clean-dry-run` 预览清理范围，`make clean` 清除构建和缓存，保留输入、交付包和工具。

[集成指南](integration/docs/cn/integration.md) · [CX55 顶层交付](integration/docs/cn/tapeout.md) · [验证](integration/docs/cn/verification.md) · [生成文件管理](integration/docs/cn/generated-files.md) · [仓库维护](integration/docs/cn/maintainer-release.md) · [IO 复用器 PPA](integration/docs/cn/mux-ppa.md) · [ECC 后端](integration/docs/cn/ecc.md)

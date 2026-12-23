# 用户设计和参考设计共享 PLL

[English](../en/pll.md)

每个用户设计在导出时选择时钟。槽位 1–127 可独立于槽位 0 使用 100 MHz，即使组装关闭参考设计也能启动。框架只实例化一个 PLL，同一时刻只有选中的槽位开钟并访问 IO。省略时钟声明的设计使用 50 MHz 板钟。

## 用户侧

在 User Kit 的 `macro.json` 顶层添加以下字段，保留原有的 `top`、`rtl` 和 `tests`。

```json
{"clock": {"source": "pll", "frequency_mhz": 100}}
```

保持 `mpc66-v1` 的五个端口，RTL 直接使用 `clock`。`source` 可取 `board` 或 `pll`，对应 50 或 100 MHz。可省略 `frequency_mhz`，填写时须为匹配的整数。模板测试台用 `` `MPC_CLOCK_MHZ `` 生成理想时钟，自定义测试台需自行匹配频率。在用户目录运行 `make check` 和 `make export`，将 `dist/` 下的新 tar 交给集成方。改变时钟需重新验证和导出。

## 开发侧

按[开发者入口](../../../README.md)准备工具。本地联合开发可用 `make setup MACRO_TOOLS=../mpc-user-kit`。将导出包放在 `integration/exports/` 下，在 `integration/assembly.json` 中填写实际文件名。以下组装只含一个用户设计。

```json
{"reference": false, "macros": [{"slot": 42, "rtl_export": "exports/user.tar"}]}
```

```sh
make pll-setup
make integrate
make regression
make tapeout-export TAPEOUT_OUTPUT=build/handoff-user-pll
make ecc-drc ECC_RUN=user-pll
make ecc-status ECC_RUN=user-pll
```

[集成配置](integration.md)自动继承导出的 `clock`。同时提交网表和 RTL 导出时也按此声明接入，组装中冲突的时钟声明会报错。只有信号网表时，在同一槽位条目显式填写 `"clock": {"source": "pll"}`。此类网表支持逻辑集成，缺少用户宏物理视图时无法直接跑 ECC。上例使用可综合的 RTL。

将 `reference` 设为 `true` 后，槽位 0 默认使用 50 MHz。需要它也使用 PLL 时，在各条构建命令中加 `REFERENCE_PLL=1`。禁用参考设计时该选项会报错。普通 `make integrate` 用轻量占位实现槽位 0，完整固件仿真和 CX55 交付使用真实 SoC。后端环境见 [ECC](ecc.md)。

```sh
make regression REFERENCE_PLL=1
make reference-test REFERENCE_PLL=1 REFERENCE_TEST=psram FAST_FLASH=0 FAST_PSRAM=0
make ecc-drc REFERENCE_PLL=1 ECC_RUN=shared-pll
```

`make pll-setup` 用 curl 将[固定的 PLL_V02p2](https://github.com/openecos-projects/ics55_ecos_pll/tree/ada5bed6c7997c6737af173830a23ab1b43caf19)安装到忽略的 `.local/ics55_ecos_pll`。已有副本可以用绝对路径 `ICS55_PLL_ROOT` 指定。`make pll-verify` 按[清单](../../technology/cx55/pll.sha256)逐项验证上游原文件。不同组装和配置使用新的输出目录与 ECC 工程名。向其他团队提供交付包前应核准该 IP 的分发许可，上游说明仍标为待定。

## 时钟与复位

[FrameTop](../../rtl/FrameTop.sv) 中的 `u_pll` 按名称连接。独立的[控制器](../../rtl/FramePllControl.sv)在未门控的板钟域工作，选中任一 PLL 槽位后先将 50 MHz 除二，再拉高 EN。配置固定为 `BP=0`、`N=32`、`SELECT=0`、`OD=3`。参考时钟 25 MHz，VCO 800 MHz，CKOUT1 为 100 MHz。切回 50 MHz 需要重建直通配置。PLL 自带旁路会输出 25 MHz，当前没有软件运行时切换。

[宏规格](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L65-L97)只给出 15 µs 典型启动时间，宏无 LOCK 引脚。EN 后等待 1024 个板钟周期（20.48 µs），再检查输出分频反馈，经过同步器开门。槽位收到两个复位有效的上升沿后才释放复位并放行 IO。启动等待结束后，连续 32 个板钟周期没有同步反馈变化会锁存故障并隔离槽位。恢复遵循[外部复位和重新选槽](design-control.md)协议。

反馈只观察输出活动，不能保证频率精度、模拟锁定或最坏启动时间。检测依赖板钟持续运行。上游模型在参考输入停止后仍可能继续输出，独立测试在反馈和门控之前注入输出停钟。启动上限、电源完整性和真实失钟行为仍需器件数据与硬件验证。

## 验证与交付范围

`make user-pll-test` 用 User Kit 导出两个设计，检查单用户、重复实例、混合时钟和共享 PLL。测试在工艺 pad 上检查时钟周期、复位和 IO，并注入停钟。完整回归读取 `assembly.lock.json`，发现 PLL 槽位时运行 `make pll-test`。`reference=false` 时跳过参考固件。

`make pll-test` 包含上述测试，还单独检查频率、复位、停钟隔离和重启，再用 9T、CDG 和原始 PLL 模型检查可迁移交付。混合测试检查用户槽位 7、空槽 127、启动中断、reference 首条 Flash 命令与重新选槽。PLL 完整回归额外执行此目标，并用[实际事件时间](../../reference/docs/verilator.md)运行启动、UART、GPIO、PSRAM。固件 CPU、定时器和 SoC 包随配置选择 50 或 100 MHz。

仿真编译官方行为模型。综合使用单独添加显式黑盒属性的声明，原始文件和来源摘要随包保存。交付 SDC 保留 1/2 与 2 倍的时钟关系。ECC 的物理实现使用板钟端口 20 ns 和 `u_pll/CKOUT1` 10 ns 两个时钟根。`REFCLK` 是分频器驱动的宏输入。此配置避免时钟树归属重叠，也避开 ECC 原生解析器无法执行的派生时钟 Tcl 循环。

后端使用 200 µm × 120 µm 的 LEF。三份 Liberty 仅提供引脚信息，MAX/WCL、TYP、MIN/ML 分别加载 max、typ、min，缺少宏内时序弧。抽象布局试验将 AVDD、DVDD、DVDD_DRV 映射到 VDD，将 AVSS、DVSS、DVSS_DRV 映射到 VSS。实际模拟电源与地连接方案需要单独确认。

PLL 工程的 ECC 布局目标密度为 0.55。直通模式沿用工具默认值。可用 `ECC_PLACEMENT_DENSITY` 覆盖布局目标，值须大于 0 且不超过 1。该参数不改变 `core_util` 或芯片尺寸。修改参数后请使用新的 `ECC_RUN` 复验。

PLL 模式的 `drc-summary.json` 记录 `filled_def_with_abstract_pll`，核对综合宏数量、固定宏、引脚关联、布线连通和填充 DEF 的内置 DRC。PLL GDS 不在公开包中，`gds_verified=false`。直通模式保留原 GDS 合并完整性检查。两种模式均不据此宣称时序收敛、宏内部几何合规或工艺签核。

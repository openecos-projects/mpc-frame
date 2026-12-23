# SoC 共享 PLL 与复位配置

[English](../en/pll.md)

[FrameTop](../../rtl/FrameTop.sv) 固定实例化一颗 `PLL_TOP u_pll`。槽位 0 和 1–127 使用同一套配置，只有被选中且存在的设计能开钟和驱动 IO。禁用参考设计也可使用全部时钟模式。

## 用户设计

采用 [`mpc73-v1` 接口](io-map.md)，工作时钟只接 `clock`。`macro.json`、导出包和[组装条目](integration.md)均不接受时钟源字段。用户无需实例化 PLL 或增加配置端口。模板用理想 50 MHz 时钟做功能测试。对 UART 等依赖频率的逻辑，请与集成方约定工作频率、分频参数和时序预算。

`make check export` 后可用同一份 RTL 包验证多个频点。网表也沿用单时钟端口，需确认实现满足目标频率。复位期间忽略 `io_in[72:53]`，运行后可正常读写。用户逻辑应允许时钟停止，并在复位时关闭输出。

## 板级操作

1. 持续提供 50 MHz 板钟。按[复位协议](design-control.md)同步拉高 `reset`，保持至少 20 个上升沿。等待芯片输出释放后再驱动复用线。仿真在拉高复位后先空出一个板钟周期，实板需满足 IO 关断时间。
2. 驱动 `user_io[6:0]` 选槽，并按下表驱动 `user_io[72:60]`。所有选择位至少在复位期间最后两个板钟上升沿保持稳定，满足建立和保持时间。直通可将 13 位全置零。不要悬空。
3. 同步释放复位，撤销选槽和 PLL 两组外部配置驱动并切换到用户 IO 协议。确保用户输出使能之前板端已释放。直接使用永久强上拉或强下拉会干扰用户输出。
4. 运行时全部 73 位载荷可用，复用线的变化不会切换时钟或槽位。重新选槽、改变频率或从失钟故障恢复时，重新执行整个复位序列。

| 外部引脚 | 复位时的功能 | 运行时的用户位 |
| --- | --- | --- |
| `user_io[6:0]` | `design_id[6:0]` | 72:66 |
| `user_io[72]` | `pll_en` | 65 |
| `user_io[71]` | `pll_bp` | 64 |
| `user_io[70:63]` | `pll_n[7:0]` | 63:56 |
| `user_io[62]` | `pll_select` | 55 |
| `user_io[61:60]` | `pll_od[1:0]` | 54:53 |

| `pll_en` | `pll_bp` | N | SELECT | OD | 13 位配置示例 | 用户时钟 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 任意 | 任意 | 任意 | 任意 | `0x0000` | 50 MHz 板钟直通，宏 EN 和 REFCLK 均低 |
| 1 | 1 | 任意 | 任意 | 任意 | `0x1800` | 25 MHz，宏 BP 传递 REFCLK |
| 1 | 0 | 32 | 0 | 3 | `0x1103` | 100 MHz |
| 1 | 0 | 32 | 0 | 2 | `0x1102` | 200 MHz |
| 1 | 0 | 20 | 1 | 2 | `0x10A6` | 250 MHz |

板钟二分频得到 25 MHz REFCLK。倍频模式下 `FVCO = 25 × N × (1 + SELECT)` MHz，`FOUT = FVCO / 2^OD`，OD 取 0–3。[PLL_V02p2 规格](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L65-L97) 要求 N ≥ 17 且 VCO 在 500–1200 MHz。SELECT 为 0 时可用 N=20–48，为 1 时可用 N=17–24。共 148 组参数，计算输出在 62.5–1200 MHz 之间，部分组合频率相同。实际可用频率取决于整条时钟路径和用户设计的时序。

非法倍频组合和空槽保持隔离，宏 EN 和 REFCLK 为低，所有槽位关钟并保持复位。四态仿真也检查未定义的必要位。硬件不能可靠检测悬空或亚稳态输入。

## 启动与失钟

[控制器](../../rtl/FramePllControl.sv) 在板钟域启动。BP 和倍频都先提供两个完整 REFCLK 周期，再使能宏。BP 固定使用安全的内部参数 `32,0,3`，输出由宏的 BP 引脚选择。直通无需等待 PLL。芯片保留电源连接，关闭表示停用宏及其参考时钟。

PLL 无 LOCK 引脚，规格只给出 15 µs 典型启动时间。EN 后等待 1024 个板钟周期（20.48 µs），再通过跨域请求应答确认输出活动。门控在低相位打开，槽位至少收到两个复位有效的时钟上升沿，随后释放复位和 IO。连续 32 个板钟周期未收到应答将锁存故障。输出停在高电平时仍会隔离，门控在时钟恢复到低电平后关闭。

活动检测依赖持续的板钟，不能保证频率精度、锁定或最坏启动时间。上游模型可能在参考输入停止后继续振荡，失钟测试在门控前注入停钟。

## 集成和验证

`make setup` 安装固定版本 Kit 并调用 `make pll-setup`。设置 `ICS55_PLL_ROOT` 可使用本地原始视图。`make pll-verify` 按[清单](../../technology/cx55/pll.sha256)逐项校验。仅含用户设计的组装示例为

```json
{"reference": false, "macros": [{"slot": 42, "rtl_export": "exports/user.tar"}]}
```

```sh
make integrate
make regression
make kit-test
make tapeout-export TAPEOUT_OUTPUT=build/handoff-200 PLL_TIMING=32,0,2
make ecc-drc ECC_RUN=user-200 PLL_TIMING=32,0,2
make ecc-audit ECC_RUN=user-200
```

`REFERENCE_PLL=1` 仅适用于启用槽位 0 的组装。它让参考固件、SoC 包和[参考仿真](../../reference/docs/verilator.md)使用 100 MHz 配置，默认使用 50 MHz。实板仍由引脚选择。参考固件只验证这两档，其他频点需适配固件和外设。`make reference-test` 和 `make reference-test REFERENCE_PLL=1` 分别覆盖启动、UART、GPIO 和 PSRAM。

`make user-pll-test` 在工艺 pad 上遍历全部 8192 个配置字的译码，测量全部 148 组倍频的输出周期，验证复位、IO 交接、非法配置及失钟。`make kit-test` 使用固定模板的一份导出包验证多档时钟和重复实例。`make pll-test` 还检查控制器、停高停低、重启、选槽中断和参考 XIP。完整回归总是执行 PLL 测试。

## 后端范围

`PLL_TIMING` 只设置[交付 SDC](tapeout.md) 和 [ECC](ecc.md) 的 CKOUT1 约束。默认 `32,0,3` 对应 10 ns，`bp` 对应 40 ns，也可传入合法的 `N,SELECT,OD`。板钟根始终为 20 ns，交付 SDC 另建 REFCLK 二分频约束。每种目标模式需独立核对时序、IO 预算和 CDC。约束不会改写硬件引脚或用户包。

仿真使用原始行为模型，综合使用显式黑盒。ECC 的布局目标密度默认为 0.55，可用 `ECC_PLACEMENT_DENSITY` 覆盖，范围为大于 0 且不超过 1。每次换输入请指定新 `ECC_RUN`。宏 LEF 为 200 µm × 120 µm。MAX/WCL、TYP、MIN/ML 使用 max、typ、min Liberty，缺少宏内时序弧。抽象实验将 AVDD、DVDD、DVDD_DRV 接 VDD，将 AVSS、DVSS、DVSS_DRV 接 VSS。模拟电源方案仍需确认。

`drc-summary.json` 的 `filled_def_with_abstract_pll` 仅覆盖合成宏数量、放置和引脚、连通性及填充 DEF 的 ECC 检查。上游未提供 PLL GDS，`gds_verified=false`。不覆盖宏内几何、时序收敛、模拟行为或代工厂签核。上游授权待确认，公开分发排除下载视图和含模型的交付目录。

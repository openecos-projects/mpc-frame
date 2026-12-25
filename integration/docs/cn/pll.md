# SoC 共享 PLL 与双模式配置

[English](../en/pll.md)

[FrameTop](../../rtl/FrameTop.sv) 固定实例化一颗 `PLL_TOP u_pll`。槽位 0 和 1–31 使用同一套配置，只有被选中且存在的设计能开钟和驱动 IO。禁用参考设计也可使用全部时钟模式。

## 用户设计

采用 [`mpc94-v1` 接口](io-map.md)，工作时钟只接 `clock`。`macro.json`、导出包和[组装条目](integration.md)均不接受时钟源字段。用户无需实例化 PLL 或增加配置端口。模板用理想 50 MHz 时钟做功能测试。对 UART 等依赖频率的逻辑，请与集成方约定工作频率、分频参数和时序预算。

`make export` 后可用同一份 RTL 包验证多个频点。网表也沿用单时钟端口，需确认实现满足目标频率。用户逻辑应允许时钟停止，并在复位时关闭输出。

## 板级操作

持续提供 50 MHz 板钟，按[板级引脚](io-map.md)连接 `slot_sel[4:0]` 与 13 根 PLL 输入。配置字从高到低为 `{pll_en, pll_bp, pll_n[7:0], pll_select, pll_od[1:0]}`。硬接线模式下保持 `mgmt_en=0`，按[复位协议](design-control.md)锁存设置。通过[管理 UART](control-plane.md)接管时，20 位配置字的 `[19:7]` 沿用这 13 位 PLL 配置，`[6:5]` 是保留位，必须写零，`[4:0]` 为槽号（0–31）。

| `pll_en` | `pll_bp` | N | SELECT | OD | 13 位配置示例 | 用户时钟 |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 任意 | 任意 | 任意 | 任意 | `0x0000` | 50 MHz 板钟直通，宏 EN 和 REFCLK 均低 |
| 1 | 1 | 任意 | 任意 | 任意 | `0x1800` | 25 MHz，宏 BP 传递 REFCLK |
| 1 | 0 | 32 | 0 | 3 | `0x1103` | 100 MHz |
| 1 | 0 | 24 | 0 | 2 | `0x10C2` | 150 MHz |
| 1 | 0 | 32 | 0 | 2 | `0x1102` | 200 MHz |
| 1 | 0 | 40 | 0 | 2 | `0x1142` | 250 MHz |
| 1 | 0 | 24 | 0 | 1 | `0x10C1` | 300 MHz |
| 1 | 0 | 28 | 0 | 1 | `0x10E1` | 350 MHz |
| 1 | 0 | 32 | 0 | 1 | `0x1101` | 400 MHz |

板钟二分频得到 25 MHz REFCLK。倍频模式下 `FVCO = 25 × N × (1 + SELECT)` MHz，`FOUT = FVCO / 2^OD`，OD 取 0–3。[PLL_V02p2 规格](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L65-L97) 要求 N ≥ 17 且 VCO 在 500–1200 MHz。[硬件译码](../../rtl/FramePllDecode.sv)只接受精确落在 100、150、200、250、300、350、400 MHz 的组合。表中列出七档默认值。另有六组等效的 `N,SELECT,OD` 参数，150 MHz 可用 `48,0,3` 或 `24,1,3`，250 MHz 可用 `20,0,1` 或 `20,1,2`，300 MHz 可用 `48,0,2` 或 `24,1,2`。共 13 组，超范围或不在档位上的参数会被拒绝。实际可用频率取决于整条时钟路径和用户设计的时序。

硬接线选择空槽或使用非法倍频组合时，EN 和 REFCLK 为低，所有槽位关钟、保持复位并隔离输出。[管理核](control-plane.md)会拒绝这类提交并保留原运行状态。四态仿真覆盖必要位未知的场景，硬件无法可靠识别悬空和亚稳态。

## 启动与失钟

[控制器](../../rtl/FramePllControl.sv) 在板钟域启动。BP 和倍频都先提供两个完整的 25 MHz REFCLK 周期，在接下来的下降沿使能宏。从首个 REFCLK 上升沿到 EN 拉高相隔 100 ns。BP 固定使用安全的内部参数 `32,0,3`，输出由宏的 BP 引脚选择。直通无需等待 PLL。关闭时停用宏及其参考时钟。电源网络由芯片集成方另行连接。

PLL 无 LOCK 引脚，规格只给出 15 µs 典型启动时间。EN 后等待 1024 个板钟周期（20.48 µs），再通过跨域请求应答确认输出活动。门控在低相位打开，槽位至少收到两个复位有效的时钟上升沿，随后释放复位和 IO。连续 32 个板钟周期未收到应答将锁存故障。输出停在高电平时仍会隔离，门控在时钟恢复到低电平后关闭。

活动检测依赖持续的板钟，不能保证频率精度、锁定或最坏启动时间。上游模型可能在参考输入停止后继续振荡，失钟测试在门控前注入停钟。

## 集成和验证

`make setup` 安装固定版本 Kit 并调用 `make pll-setup`。设置 `ICS55_PLL_ROOT` 可使用本地原始视图。`make pll-verify` 按[清单](../../technology/cx55/pll.sha256)逐项校验。原版模型默认缓存在 `.local/ics55_ecos_pll/verilog/PLL_TOP.behavioral.v`。运行 `make integrate` 后可直接查看 `build/assembly/pll/verilog/PLL_TOP.behavioral.v`。交付包内的 `simulation.f` 也使用包内同名文件。用户 Kit 只导出用户逻辑和测试，使用框架提供的单一时钟。

[仿真适配器](../../rtl/FramePllSim.sv)为模型提供理想电源。上游行为模型会检查全部六个端口，缺少供电时无法正常起振。综合只使用 `PLL_TOP` 黑盒，六个电源端在 [FrameTop](../../rtl/FrameTop.sv) 中全部留空。

仅含用户设计的组装示例为

```json
{"reference": false, "macros": [{"slot": 1, "rtl_export": "exports/user.tar"}]}
```

```sh
make integrate
make regression
make kit-test
make tapeout-export TAPEOUT_OUTPUT=build/handoff-200 PLL_TIMING=32,0,2
make ecc-drc ECC_RUN=user-200 PLL_TIMING=32,0,2
make ecc-audit ECC_RUN=user-200
```

`REFERENCE_PLL=1` 仅适用于启用槽位 0 的组装。它让参考固件、SoC 包和[参考仿真](../../reference/docs/verilator.md)使用 100 MHz 配置，默认使用 50 MHz。实板由独立引脚或管理核配置。参考固件只验证这两档，其他频点需适配固件和外设。`make reference-test` 和 `make reference-test REFERENCE_PLL=1` 分别覆盖启动、UART、GPIO 和 PSRAM。

`make user-pll-test` 在工艺 pad 上遍历全部 8192 个配置字的译码，测量七档共 13 组倍频的输出周期，检查 UART 接管用户槽至 400 MHz 和硬件回退至 50 MHz，验证复位、独立引脚、非法配置及失钟。`make kit-test` 使用固定模板的一份导出包验证多档时钟和重复实例。`make pll-test` 还检查控制器、停高停低、重启、选槽中断和参考 XIP。完整回归总是执行 PLL 测试。

## 后端范围

`PLL_TIMING` 只设置[交付 SDC](tapeout.md) 和 [ECC](ecc.md) 的 CKOUT1 约束。默认 `32,0,3` 对应 10 ns，`bp` 对应 40 ns，也可传入合法的 `N,SELECT,OD`。板钟根始终为 20 ns，交付 SDC 另建 REFCLK 二分频约束。每种目标模式需独立核对时序、IO 预算和 CDC。约束不会改写硬件引脚或用户包。

仿真使用原始行为模型，综合使用显式黑盒。ECC 的布局目标密度默认为 0.55，可用 `ECC_PLACEMENT_DENSITY` 覆盖，范围为大于 0 且不超过 1。每次换输入请指定新 `ECC_RUN`。宏 LEF 为 200 µm × 120 µm。MAX/WCL、TYP、MIN/ML 使用 max、typ、min Liberty，缺少宏内时序弧。`AVDD`、`AVSS`、`DVDD`、`DVSS`、`DVDD_DRV`、`DVSS_DRV` 暂不加入 ECC 全局电源连接。统一电源网络完成后需更新供电契约并重新检查连通性。

`drc-summary.json` 的 `filled_def_with_abstract_pll` 仅覆盖合成宏数量、放置和引脚、连通性及填充 DEF 的 ECC 检查。上游未提供 PLL GDS，`gds_verified=false`。不覆盖宏内几何、时序收敛、模拟行为或代工厂签核。上游授权待确认，公开分发排除下载视图和含模型的交付目录。

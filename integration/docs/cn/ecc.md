# 用 ECC 实现 FrameTop

[English](../en/ecc.md)

所有组装均含一颗[共享 PLL](pll.md)。`PLL_TIMING=32,0,3` 是 100 MHz 输出约束的缺省值，`PLL_TIMING=bp` 约束 25 MHz。`REFERENCE_PLL=1` 配置槽位 0 的固件和仿真。实板通过独立引脚或[管理核](control-plane.md)选钟。验收到含抽象宏的填充 DEF，排除 GDS。

默认的 [assembly.json](../../assembly.json) 启用槽位 0 的 reference SoC，包含实际时钟门、CDG IO 与外接存储器接口。ECC 直接读取 [CX55 交付](tapeout.md) 中的综合源文件和工艺单元端口声明。仿真模型和加速存储器不参与综合。使用信号网表视图的客户硬宏缺少完整的 LEF、Liberty 和 GDS 绑定，入口会拒绝这种配置。支持与框架一起综合的 RTL 视图。

`make management-audit ECC_RUN=chip-drc` 在 DRC 通过后核对 123 个信号 pad、顶层端口方向、连线、槽位时钟门、PLL、工具和源码摘要。默认组装仅包含槽 0 的参考 SoC。

综合完成后运行 `make mapped-reference-test ECC_RUN=chip-drc`。测试检查空槽隔离，并在四种配置下核对槽 0 的时钟周期和首条 Flash 读命令。管理核使能但尚未接管时，`pll_en=1`、`pll_cfg=000` 选择 25 MHz BP。保持 `pll_en=1` 并将 `pll_cfg` 设为 `100`，即可选择 250 MHz 预置（`N,SELECT,OD` 为 `40,0,2`）。UART 也可用 `20,1,2` 配置 250 MHz。UART 接管后输出 100 MHz，硬件屏蔽后恢复为 50 MHz。综合网表仿真只检查功能，实际频率还需时序验证。

## 环境

1. 运行 `make setup`。验证环境使用 Python 3.12。
2. 准备 [ECOS 安装器的 CLI nightly](https://github.com/openecos-projects/ecos-installer/releases/tag/v0.1.0-nightly.20261222) 和配套 OSS CAD Suite。让 `ecc` 位于 PATH，或用 `ECC` 指向它。使用解包目录时，设置 `CHIPCOMPILER_OSS_CAD_DIR`、`CHIPCOMPILER_ECC_SIZER_ROOT`、`CHIPCOMPILER_KEPLER_FORMAL_ROOT`。保证布局工具可以访问 CUDA 设备。日志中的 `ecc version` 和发行包 `ecos-manifest.toml` 一起标识工具版本。
3. 将 `ICS55_PDK_ROOT` 指向 [ICsprout55 主线提交 525ac377](https://github.com/openecos-projects/icsprout55-pdk/tree/525ac37736bc43223259d853e20314f5bf60fe33)。按 PDK 的发布清单补齐 9T SVT、LVT、HVT 的 BASIC NLDM 和 GDS，以及 CDG IO 和 PAD 的 GDS。运行前会检查[固定输入](../../backend/pdk.sha256)和发布文件摘要。工程的 `process/` 用符号链接提供 ECC 所需的 RC 文件路径，保留原 PDK 目录结构。
4. 将本机路径保存在环境变量或忽略的 `.local/env.sh` 中。各命令在仓库根目录执行。

## 管理核 ROM

顶层在 `u_manager/u_rom` 实例化一个同步 ROM 硬宏。ECC 需要团队内部的编译器产物和可访问的共享文件系统。用 `ROM_COMPILER_URL` 指定服务根地址，省略 `/help`。下列命令会把 [control.romcode](../../management/control.romcode) 发送到此服务，按配置及固件内容生成或复用只读目录，将路径保存在 `.local/management-rom.path`。

```sh
make management-rom-setup
make management-rom-compiler-test
```

已有产物时，可将 `ICS55_ROM_ROOT` 指向含 `generation.json` 的目录并直接执行第二条命令。该变量优先于本地路径文件。测试使用 RISC-V GNU binutils 校验固件，逐字检查便携模型、编译器精简模型和完整模型，并用完整模型运行管理核。完成综合后，`mapped-reference-test` 也从该次 ECC 快照加载完整模型和同一份镜像。

宏为 `ics55_ecos_rom_256x32_m8_b1`，单 bank，列复用比 8，使用无环布局。ECC 在 `build/ecc/<ECC_RUN>/rom/` 保存已校验的 LEF、GDS、仿真及五角 Liberty 等输入，在 `inputs.json` 记录工具版本、固件摘要及各文件摘要。`MAX/WCL/TYP/MIN/ML` 依次使用 SS 125 °C、SS −40 °C、TT 25 °C、FF −40 °C、FF 125 °C。电压依次为 1.08、1.08、1.20、1.32、1.32 V。板钟固定为 50 MHz。重新生成宏时检查尺寸、[宏位置](../../backend/frame.toml)、电源接入和时序。工艺文件只用于授权环境，勿将编译器目录或 ECC 工程公开。

## 布局规划检查

```sh
make ecc-floorplan ECC_RUN=chip-fp
```

ECC 运行到 `post_floorplan`，默认工程名为 `reference-floorplan`。检查 PLL 和 ROM 实例与信号引脚、PLL 电源留空、IO 核心电源连接报告和悬空条带告警。对 ECC 的 CX55 DEF，还会逐段检查 VDD、VSS 的 RDL 水平条带上是否存在同网过孔中心。`floorplan-summary.json` 记录检查结果和 DEF、日志摘要。布线、电源网络完整连通性和 DRC 需要单独检查。

`make ecc-synth` 和 `make ecc-floorplan` 要求综合后生成建立、保持路径和有效的最差裕量。缺少时序报告会使检查失败。负裕量会保留在报告中供诊断。判断收敛时，还需逐模式核实选择器后的时钟传播及电气检查。

## 预布局修复

```sh
make ecc-preplace ECC_RUN=chip-pre
```

使用新工程从综合运行到 ECC Sizer 的 `preplace`。默认工程名为 `reference-preplace`。该阶段在标准单元放置前修复高扇出网络，保留 `floorplan-summary.json`，并在 `preplace-summary.json` 记录实例变动、输出摘要和修复后的 RDL 接触检查。检查会拒绝固定位置变化、实例删除和供电条带数量变化。此时没有布线寄生参数，需在布局布线后复查转换时间、电容和时序。

## 运行到 DRC

槽 0 参考组装使用 50 MHz 板钟和 100 MHz PLL 输出约束。默认布局目标密度为 0.55，[合法化配置](../../backend/frame.toml)在标准单元一侧预留 3 个放置站点，为引脚布线留出空间。`ECC_PLACEMENT_DENSITY` 只改变目标密度。更换组装或物理参数后需重新检查布线和填充后版图。

```sh
make ecc-drc ECC_RUN=chip-drc REFERENCE_PLL=1 PLL_TIMING=32,0,3
make ecc-status ECC_RUN=chip-drc
make ecc-audit ECC_RUN=chip-drc
make management-audit ECC_RUN=chip-drc
make mapped-reference-test ECC_RUN=chip-drc
```

`make ecc-drc` 创建独立工程，默认名 `reference-drc`。可传入 `ASSEMBLY` 和 `LIBRARIES`。ECC 从综合运行到内置 DRC，使用填充后的 DEF。中断后用 `make ecc-resume ECC_RUN=chip-drc` 继续同一范围。恢复和查询都要指定原来的工程名。修改输入后请换新名字。该流程到 DRC 为止，不调用后续签核命令。

ECC 先运行至填充，脚本在 `drc-inputs.json` 中记录该次填充的运行编号、DEF 和 Verilog 摘要，再由 ECC 继续执行 LVS 和 DRC。恢复时复核这些输入。已执行检查但缺少原始摘要的工程需新建运行。验收要求活动网络连通、布线违规为零、实体数量一致、信号与 VDD/VSS 网络无开短路，并核对两次请求的输入、运行编号、明细和 `quality.lvs.clean`、`quality.drc.clean`。核对一颗已放置的 PLL、信号引脚及交付清单指定的供电状态。当前六个 PLL 电源端留空，电源网络接入后需重新验证。PLL 范围见 [PLL 文档](pll.md)。

成功后 `build/ecc/chip-drc/drc-summary.json` 记录证据和 `input_binding=precheck`。`make ecc-audit` 只读复核。复查已归档的 DEF 可指定 `ECC_ARCHIVED_SUMMARY` 指向可信的既有摘要，直接从 impl 派生的工作区另指定 `ECC_WORKSPACE`。这种复核标记为 `archived_def`，只能确认历史 DEF 摘要和现存报告，无法补证检查前的网表摘要。

零违规只覆盖 ECC 针对填充后 DEF 执行的规则。GDS 合并检查只验证文件完整性。此结果不包含独立 GDS 规则检查、密度、天线、布线后 STA、EMIR 或代工厂签核。

## 其他运行范围

```sh
make ecc-check
make ecc-synth
make ecc-backend ECC_RUN=chip01
make ecc-status ECC_RUN=chip01
make ecc-signoff ECC_RUN=chip01
```

三个创建项目的命令可以独立使用。检查和综合的默认名称分别是 `reference-check` 和 `reference-synth`。完整流程及其查询命令默认使用 `reference`。更换输入或重跑时指定新的 `ECC_RUN`，避免覆盖已有证据。可传入 `ASSEMBLY` 和 `LIBRARIES`。综合限定到 synthesis，完整实现使用 `rtl2gds`。恢复中断的流程用 `make ecc-resume ECC_RUN=chip01`，它复用该项目的快照及运行范围，并核对 ECC 和 PDK。参数调整用项目目录下的 `ecc param set ... --workspace impl`。

`ecc-backend` 完整实现及其恢复运行只要生成了工作区，都会分别收集状态、检查清单和 ECC 签核结果。即使实现被质量门阻止，仍然记录后续检查的日志并保留原始失败。任一命令失败时整体返回失败。仅综合的运行不做物理签核。每个项目在 `build/ecc/<ECC_RUN>/` 中保存 `ecc.toml`、`filelist.f`、`handoff/tapeout.lock.json`、`inputs.json` 和编号日志。Python 只准备工程、记录输入和调用 ECC。每次执行使用短的独立临时目录。进入项目可直接查看进度和失败详情。

```sh
cd build/ecc/chip01
ecc status --workspace impl --plain
ecc report checklist --workspace impl --json
ecc signoff check --workspace impl --plain
```

## 约束与范围

- [时序输入](../../backend/timing.toml) 对应 50 MHz 板级时钟，输入延迟最大 2 ns、最小 −0.1 ns，输出延迟最大 1 ns、最小 −0.1 ns，输入转换时间 0.2 ns。ECC 提供负载和时钟不确定度。无手工复位或跨时钟路径豁免。CKOUT1 是独立时钟根，默认周期 10 ns。交付包的独立 SDC 不参与 ECC 流程。
- [物理配置](../../backend/frame.toml) 为四边 [IO 环](../../backend/io.json) 横向预留 140 µm、纵向预留 140.4 µm，目标核心利用率为 16%。显式保留 RTL 的门控单元，禁止综合额外插入 CKGT 门控，避免单负载时钟树无法构建。所有组装均由 ECC 将 PLL 固定在左下角 (195.8, 154.8) µm，镜像方向 MX，为左侧 RDL 地线留出过孔空间，并保持 MET3 条带与 MET4 过孔阵列的间距。每次更换设计后仍需检查填充 DEF 的连通性与 DRC。
- 主线 LEF 的 PFILL2 宽 2 µm，POC 只覆盖一侧的 1 µm。IO 填充列表改用 PFILL1 覆盖这类间隙，保留 PVDDPOC 和独立的 POC 网络。
- 默认 `ECC_OPT=diff_opt` 使用 ECC 的布局后优化、diff_sizing、CTS 和合法化。IO 环模式下外部端口在 DEF 中缺少独立布线形状，CTS 后的 Sizer 在 clock 端口报 GRT-0042。该配置省略 `timing_optimization`，因此缺少该步骤的建立、保持和电气修复。要复现 Sizer 路径，使用 `make ecc-backend ECC_OPT=timing_optimization ECC_RUN=sizer01`。
- 综合映射使用 SS 1.08 V、125 °C。布线后计划用 SS 两温度配 Cworst 和 RCworst、TT 25 °C 配 TYPICAL、FF 两温度配 Cbest 和 RCbest，共九组。两温度为 −40 °C 和 125 °C。IO 供电分别为 2.97、3.30、3.63 V。芯片功耗和电源分析只取 ECC 的 power_analysis 和 emir 结果。
- 逐项查看 `impl/home/flow.json`、各步骤的 `log/`、`feature/`、`report/` 和签核检查。布线器内部违规统计、GDS 合并、LVS、DRC、天线、等价性和提取后时序各自独立。结果只覆盖实际完成的检查和相应输入。保留失败、未运行、缺少规则和无模型项目。未覆盖代工厂签核。

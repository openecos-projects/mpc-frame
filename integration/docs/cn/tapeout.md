# ICsprout55 顶层逻辑交付

[English](../en/tapeout.md)

交付包包含[共享 PLL](pll.md) 的原始行为模型、显式黑盒、LEF、Liberty、约束和来源记录。`tapeout.lock.json` 的 `pll.timing` 记录约束目标，`reference_hz` 记录参考固件频率。

[管理核 ROM](control-plane.md)由 `management/control.romcode` 指定内容。`simulation.f` 使用内嵌镜像的 `models/FrameRomModel.sv`，`synthesis.f` 只引入 `checks/FrameRomBlackbox.sv` 作为 ROM 定义。`tapeout.lock.json` 的 `management.rom` 标明宏名、实例、配置和镜像 SHA-256。物理实现按 [ECC 说明](ecc.md)另行绑定内容匹配的编译器视图。用户提交仍禁止外部初始化文件。

交付目录中的 `pll/verilog/PLL_TOP.behavioral.v` 和 `rtl/FramePllSim.sv` 仅进入 `simulation.f`。清单中的 `pll.simulation_model` 给出模型路径，`pll.multiply_mhz` 列出七档，`pll.supplies=unconnected` 表示六个供电端等待统一连接。

`tapeout.lock.json` 的 `interface` 为 `mpc109-v1`。`management` 记录 CPU 来源摘要、专用配置引脚、UART 波特率和命令宽度。`io_pad_by_bit[n]` 记录用户位 `n` 对应的[物理引脚](io-map.md)。`management/` 随附固件源码、[上位机工具](control-plane.md)和许可文件。

FrameTop 共有 123 根信号引脚。日常组装使用逻辑引脚和轻量 slot 0 占位，正式交付通过 `FRAME_CX55` 连接工艺单元，并在启用 reference 时加入真实 SoC。两步使用相同的 `ASSEMBLY=...`。默认交付目录为 `dist/tapeout/`，已有目录不会被覆盖。

`make tapeout-export` 对本次输入重新运行组装 lint 和随包边界测试。验证失败时不发布交付目录。`tapeout.lock.json` 中的 `validation` 记录 Verilator 版本及组装 lint 结果。用每个槽位的 `artifact` 摘要查询 `validation.artifacts` 中的状态、测试名和已测视图。摘要包含测试、设计视图及依赖库指纹。`passed` 表示随包测试通过，`structural_only` 表示未提供功能测试。交付包 README 列出仅完成结构检查的槽位。参考固件、工艺 pad 和物理实现使用独立的[验证流程](verification.md)。

```sh
make integrate
make technology-test
make tapeout-export
make tapeout-export TAPEOUT_OUTPUT=build/another-handoff
verilator --lint-only --timing --timescale 1ns/1ps --top-module FrameTop -F dist/tapeout/elaboration.f
```

## 工艺绑定

模型来自 [ICsprout55 525ac377](https://github.com/openecos-projects/icsprout55-pdk/tree/525ac37736bc43223259d853e20314f5bf60fe33)。源路径、提交、许可证及原始字节的 SHA-256 见 [provenance.json](../../technology/cx55/provenance.json)。导出时校验四个模型和实际配置的功能库。

| 信号 | 单元和设置 |
| --- | --- |
| clock | POSCXFR，E=1，XIN 接引脚，XC 驱动内部时钟，XOUT 悬空 |
| reset, slot_sel[4:0], pll_en, pll_cfg[2:0], mgmt_en, mgmt_rx | PDISDU，IE=1，ST、PU、PD 均为 0 |
| mgmt_tx | PDBSDU，OE 恒为 1，空闲高 |
| user_io[108:0] | PDBSDU，OE 由选中设计驱动，IE=1 支持读回，ST、PU、PD 均为 0，S2..S0=011 |
| 已占用槽位时钟 | CKGTX1_9TSVT，CK、E、Q 分别为源时钟、使能、门控时钟，TE=0 |

默认依赖 `ics55-9t-basic` 合并 9THVT、9TLVT 和 9TSVT 的非电源端口模型。功能视图删除 specify 时序检查，把原由检查驱动的 delayed_* 输入零延时接回对应引脚，保留内部反相信号。仅合并完全相同的 UDP 定义。已有网表必须引用正确的单元及端口，显式声明的库依赖也必须匹配摘要。

`make technology-test` 在独立目录调用 User Kit 导出 RTL 并仿真 9T 触发器和反相器网表，核对两侧功能库摘要，再把同一交付接入槽位 1 和 31，复测 RTL、网表及搬移后的交付。组装时会展开每个测试的直接子实例 `dut`，检查它绑定到清单指定的模块。没有提供测试的独立网表仅做结构检查。

## 文件与使用范围

| 文件 | 用途 |
| --- | --- |
| synthesis.f | 顶层 RTL、网表宏黑盒及选用的 RTL 宏。后端链接真实时序库 |
| simulation.f | 真实逻辑视图、IO 原件和标准单元功能模型。仿真器需支持四态、UDP 和 MOS 开关 |
| elaboration.f | 基于工艺端口黑盒的结构检查 |
| rtl/、macros/、reference/ | 顶层、宏和可选 SoC。导出时从 memory.yml 重新生成 soc_pkg.sv，Flash 和 PSRAM 器件接外部引脚 |
| models/ | 功能模型、IO 模型和许可证。original/ 保留三份标准单元原件供校验 |
| constraints/ | FrameTop.sdc 时序模板和 preserve_macros.tcl 宏保护脚本 |
| tapeout.lock.json、provenance.json | 槽位、逻辑视图、模型来源和文件摘要 |

路径相对交付目录。Icarus 在此目录运行，编译 reference 使用 `-g2012 -gno-assertions -f simulation.f` 并提供测试台。checks/ 下的仿真副本显式声明 PLIC 生成索引，将 RCU 测试时钟位分离到独立变量。RCU 分频选择在复位建立且选择值未知时沿用默认值，释放后仍检查未知编码。综合使用原件。Icarus 跳过并发断言，测试台保留过程检查。工具基线见[验证说明](verification.md)。

`make technology-test` 在移走输入后检查两种交付包。网表用例覆盖两个槽位、空槽、时钟门隔离、触发器、两类反相器、IO 读回、争用与释放。reference 用例独立检查 PSRAM 地址译码，并从外部引脚检查复位高阻、UART 空闲和首条 SPI 读命令。完整软件回归使用 Verilator 的逻辑引脚。四态测试尚未覆盖全部单元或完整固件启动。

## 后端边界

[ECC 后端](ecc.md)直接使用板级时序约束。以下内容说明逻辑交付包及独立 SDC 模板的使用边界。

后端在 read/link 后、compile 前运行 `constraints/preserve_macros.tcl`。核对硬宏实例、LEF、Liberty、Verilog 端口方向、IO 驱动档位和时钟传播。保护封装到 pad 的外部网络，常量用 tie 单元实现并检查扇出。供电、宏物理视图、布局布线和签核由后端管理。

SDC 指定板钟 20 ns、参考输入 40 ns，CKOUT1 默认 10 ns，可用 `PLL_TIMING` 改变目标。最大输入和输出延迟分别为 2 ns 和 1 ns。按板级要求设置 `FRAME_INPUT_MAX_NS`、`FRAME_OUTPUT_MAX_NS`、`FRAME_IO_MIN_NS`、`FRAME_INPUT_TRANSITION_NS` 和 `FRAME_OUTPUT_LOAD_PF`。复位释放从上升沿控制逻辑发射，需按实际门控时钟检查。模板不自动切断复位、CDC 或载荷路径。独立重载网表、约束和寄生参数，核对 RC 单位、未约束端点、建立与保持、IO/OE 和电气限制。[复用器 PPA](mux-ppa.md) 只评估局部组合逻辑。

交付目录包含原始工艺模型。还会复制 PLL 的上游行为模型、黑盒、LEF、Liberty 和说明文件。请仅在许可允许的范围内分发。上游 [PLL 许可](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L7)待定，公开发布时排除交付目录、PLL 下载缓存和 ECC 工作区。

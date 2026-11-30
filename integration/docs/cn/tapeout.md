# CX55 顶层交付

[English](../en/tapeout.md)

本流程在开发者集成层生成可交给团队后端的逻辑工程。用户仍只接入 MacroTop、运行 Verilator、导出 RTL；宏的 GDS、LEF、Lib 和电源／版图数据由团队后端管理，不流入本框架。

## 使用

```sh
# 配置 integration/assembly.json
make integrate
make tapeout-export
# 重新导出时指定新目录，已有交付包不会被覆盖
make tapeout-export TAPEOUT_OUTPUT=dist/tapeout-rev2
```

外部配置文件通过相同的 `ASSEMBLY=...` 传给上述命令。修改框架或工艺绑定后，维护者运行 `make regression` 和 `make technology-test`。

`technology-test` 需要 Icarus Verilog（`iverilog`、`vvp`）和 Verilator 5.050。也可通过环境变量 IVERILOG/VVP 指定工具。普通用户 RTL 仿真仍使用 Verilator。工艺测试使用真实 UDP、MOS 和双向引脚模型，覆盖输入、输出、读回、释放、空槽位、槽位切换、ICG 时钟隔离及标准单元网表；同时检查导出包迁移后不依赖原工作目录。

## 顶层与单元

`FrameTop` 外部接口保持 `clock`、`reset`、`user_io[72:0]`。普通仿真使用逻辑引脚；顶层交付清单启用 `FRAME_CX55`：

| 位置 | 工艺单元／行为 |
| --- | --- |
| clock | P65_1233_PWE，E=1，XC 接内部时钟，XOUT 不连接 |
| reset、user_io[6:0] | P65_1233_PBMUX，OE=0、IE=1，只作输入 |
| user_io[72:7] | P65_1233_PBMUX，OE 来自选中宏的 io_oe，IE=1 保持引脚读回 |
| 每个设计时钟 | ICGX1H7L，CK/E/ECK 对应时钟、使能、门控时钟 |

PBMUX 使用 CMOS 输入、8 mA 档位（DS1:DS0=10），关闭上下拉和开漏。payload 输出时仍启用输入通路，以满足 io_in 的引脚读回契约。宏保持为 FrameTop 的直接子实例，新增 pad 不引入宏注册层。电源引脚连接、供电 pad 插入和电源环由团队后端完成。

## 交付目录

默认输出 `dist/tapeout/`，只包含逻辑源、Verilog 模型和约束：

| 文件／目录 | 用途 |
| --- | --- |
| synthesis.f | 顶层综合清单；网表宏使用黑盒接口，RTL fallback 使用真实 RTL；工艺单元由团队后端库链接 |
| simulation.f | 真实宏网表／RTL、IO 模型及标准单元功能模型；供支持 UDP/MOS 的仿真器使用 |
| elaboration.f | 用工艺单元端口黑盒检查顶层连接；仅供结构检查，不能用于功能仿真 |
| rtl/、macros/ | 顶层、生成的直接实例、固定宏接口与所选逻辑视图 |
| reference/ | 开启 slot 0 时包含真实 reference 源和头文件，不包含外部 flash/PSRAM 仿真器件 |
| constraints/FrameTop.sdc | 可覆盖参数的时序模板 |
| constraints/preserve_macros.tcl | read/link 后、compile 前保护网表宏实例，实例不存在时报错 |
| models/ | 仅仿真使用的功能模型，不加入顶层综合输入；original/ 仅保留三份原始 0110 标准单元模型用于来源核对 |
| tapeout.lock.json | 槽位、宏版本、cell、依赖摘要和交付文件 SHA-256 |
| provenance.json | 迁入模型的来源和原始 SHA-256 |

清单路径相对导出目录；Verilator 使用 `-F`，Icarus 可进入交付目录后使用 `-f`。例如 `verilator --lint-only --timing --timescale 1ns/1ps --top-module FrameTop -F dist/tapeout/elaboration.f`。团队后端读取 synthesis.f，关联宏的时序和物理数据，完成电源、布局布线及签核。不要把仿真模型或 elaboration.f 中的工艺黑盒当成真实工艺库。

`make integrate` 生成的 simulation.f 用于日常逻辑验证；其 synthesis.f 是通用组装中间产物。面向 CX55 的完整交付使用 `make tapeout-export`，它会自动带上真实 reference，避免使用普通 lint 的 slot 0 占位逻辑。

## 时序与模型边界

SDC 默认时钟周期 10 ns、最大输入延迟 2 ns、最大输出延迟 1 ns。可在 source 前设置 `FRAME_CLOCK_PERIOD_NS`、`FRAME_INPUT_MAX_NS`、`FRAME_OUTPUT_MAX_NS`、`FRAME_IO_MIN_NS`、`FRAME_INPUT_TRANSITION_NS`、`FRAME_OUTPUT_LOAD_PF`。这些值必须由团队按板级接口和实际负载确认。输入转换时间覆盖 clock、reset 和 user_io。约束使用顶层时钟和库可识别的 ICG，不自动添加 reset／CDC false path；时序例外需要按实际协议审核。常规本地回归验证逻辑与结构，不执行 STA 或物理签核。

仅已装配槽位实例化 ICG。ICG 后的时钟树、复位分配、输出驱动及短路径保持时间修复由团队后端完成；综合网表中的负载／转换时间违例本身不构成给用户 RTL 增加流水级或固定缓冲链的理由。内部复位按实际控制器的上升沿路径分析，不能用测试台的释放时刻替代。独立的综合和 STA 预检查也不能代替 CTS、布线寄生及完整 IO/OE 时序验证。

团队后端接入要求：

- 核对 LEF 与 Liberty／Verilog 的端口方向。团队现有 IO LEF 中 PBMUX 的 C、PAD 和 PWE 的 XC、XOUT 被标成 INPUT；正确方向分别为 OUTPUT、INOUT、OUTPUT、OUTPUT。错误方向会影响 CTS 驱动识别和缓冲插入。修正应在团队后端的受控库视图中完成，并记录来源，不能修改 RTL 来迁就错误方向。
- 保护封装端口与 pad 的外侧网络，缓冲和驱动修复发生在 pad 内侧。常量控制信号需要映射为真实 tie cell，并处理扇出；不能交付没有驱动的 one_／zero_ 网络。
- 检查后端工具的 RC 单位，并重新读取导出的网表、SDC 和寄生文件复核时序及约束覆盖；仅检查工具内存中的设计不足以发现导出问题。逐项解释禁用输出和常量引起的未约束端点，不能统一隐藏告警。

Liberty、LEF、寄生参数及工艺角由团队后端维护，并与所用单元模型核对；这些物理和时序输入不加入用户配置或逻辑导出包。

集成层标准单元库统一使用 **0110 H7CH/H7CL/H7CR**，依赖名为 `cx55-h7c-0110`。三份原始 Verilog 位于 `integration/technology/cx55/models/`；来源和 SHA-256 记录在 provenance.json，原始文件保持不变。

该依赖配置 `"functional": true`。工具按语法树移除功能仿真视图中的 `specify` 时序块，解决该库部分 ifnone 时序路径与 pyslang 的兼容问题，保留单元名、端口、门级逻辑及 UDP。只有此显式选项允许忽略相应时序诊断，其他语法错误仍会报错。相同公共 UDP 只保留一次，同名不同内容则拒绝。生成的模型仅用于逻辑验证，不作时序签核。

`simulation.f` 使用功能视图 `models/cx55-h7c-0110.sv`。此环境只做功能网表仿真；`models/original/` 用于来源核对，不加入仿真清单。交付前会核对全部原始单元／IO 模型的摘要，并确认配置中的实际功能库与记录的 0110 模型一致。模型中的隐式网络和 timing notifier 告警设置局限于库文件，用户 RTL／网表维持原检查规则。工艺回归覆盖 H7CL 触发器和 ICG，以及 H7CR/H7CH 组合单元，不宣称验证过全部库单元。

未来更换工艺库时，在 integration/libraries.json 中配置对应 Verilog 模型并使用不同依赖名；调整顶层工艺绑定和交付配置后重新验证。独立 User Kit 仓库不包含工艺模型、顶层约束或本页。

reference 的 soc_pkg.sv 在导出时从当前 config/memory.yml 重新生成，写入交付包 reference/generated/，无需先运行仿真；普通 reference 仿真生成物位于 integration/reference/build/generated/。生成包不会写回源码目录。

# ICS55 v2 顶层交付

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
| clock | POSCX，E=1，XC 接内部时钟，XOUT 不连接 |
| reset、user_io[6:0] | PDISDU，IE=1，只作输入 |
| user_io[72:7] | PDBSDU，A 接 io_out，OE 接选中宏的 io_oe，IE=1 保持 C 端读回 |
| 每个设计时钟 | CKGTX1_9TLVT，CK/E/Q 对应时钟、使能、门控时钟，TE=0 |

PDISDU 和 PDBSDU 采用 ST=0、PU=PD=0。根据《ICsprout CMOS055 I/O Library Userguide》表 3-3，PDBSDU 使用 S2/S1/S0=011，保留 3.3 V 下的 8 mA 驱动目标。后端需按实际供电和负载复核。payload 输出时仍启用输入通路，以满足 io_in 的引脚读回契约。宏保持为 FrameTop 的直接子实例，新增 pad 不引入宏注册层。电源引脚连接、供电 pad 插入和电源环由团队后端完成。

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
| models/ | 仅仿真使用的功能模型，不加入顶层综合输入；original/ 仅保留三份原始 9T 标准单元模型用于来源核对 |
| tapeout.lock.json | 槽位、宏版本、cell、依赖摘要和交付文件 SHA-256 |
| provenance.json | 迁入模型的来源和原始 SHA-256 |

清单路径相对导出目录；Verilator 使用 `-F`，Icarus 可进入交付目录后使用 `-f`。例如 `verilator --lint-only --timing --timescale 1ns/1ps --top-module FrameTop -F dist/tapeout/elaboration.f`。团队后端读取 synthesis.f，关联宏的时序和物理数据，完成电源、布局布线及签核。不要把仿真模型或 elaboration.f 中的工艺黑盒当成真实工艺库。

`make integrate` 生成的 simulation.f 用于日常逻辑验证；其 synthesis.f 是通用组装中间产物。面向 ICS55 v2 的完整交付使用 `make tapeout-export`，它会自动带上真实 reference，避免使用普通 lint 的 slot 0 占位逻辑。

## 时序与模型边界

SDC 默认时钟周期 10 ns、最大输入延迟 2 ns、最大输出延迟 1 ns。可在 source 前设置 `FRAME_CLOCK_PERIOD_NS`、`FRAME_INPUT_MAX_NS`、`FRAME_OUTPUT_MAX_NS`、`FRAME_IO_MIN_NS`、`FRAME_INPUT_TRANSITION_NS`、`FRAME_OUTPUT_LOAD_PF`。这些值必须由团队按板级接口和实际负载确认。输入转换时间覆盖 clock、reset 和 user_io。约束使用顶层时钟和库可识别的 ICG，不自动添加 reset／CDC false path；时序例外需要按实际协议审核。常规本地回归验证逻辑与结构，不执行 STA 或物理签核。

仅已装配槽位实例化 ICG。ICG 后的时钟树、复位分配、输出驱动及短路径保持时间修复由团队后端完成；综合网表中的负载／转换时间违例本身不构成给用户 RTL 增加流水级或固定缓冲链的理由。内部复位按实际控制器的上升沿路径分析，不能用测试台的释放时刻替代。独立的综合和 STA 预检查也不能代替 CTS、布线寄生及完整 IO/OE 时序验证。

团队后端接入要求：

- 核对 LEF 与 Liberty／Verilog 的端口方向。PDISDU 的 PAD 为输入，PDBSDU 的 PAD 为双向，两者的 C 为输出。POSCX 的 XC 和 XOUT 都是输出。POC 和供电引脚由后端连接。
- 保护封装端口与 pad 的外侧网络，缓冲和驱动修复发生在 pad 内侧。常量控制信号需要映射为真实 tie cell，并处理扇出；不能交付没有驱动的 one_／zero_ 网络。
- 检查后端工具的 RC 单位，并重新读取导出的网表、SDC 和寄生文件复核时序及约束覆盖；仅检查工具内存中的设计不足以发现导出问题。逐项解释禁用输出和常量引起的未约束端点，不能统一隐藏告警。

Liberty、LEF、寄生参数及工艺角由团队后端维护，并与所用单元模型核对；这些物理和时序输入不加入用户配置或逻辑导出包。

集成层使用主线 ICS55 v2 的 **9T HVT、LVT、SVT** 标准单元库，依赖名为 `ics55-9t`。三份标准单元模型、GPIO 模型和许可证位于 `integration/technology/cx55/models/`。同级 `provenance.json` 记录上游提交、文件路径和 SHA-256。交付前会核对全部模型的原始摘要和工艺版本，并确认配置的功能库与这些模型一致。

`ics55-9t` 配置了 `"functional": true`。工具按语法树移除标准单元模型中的 `specify` 时序块后，将原本由 `$setuphold` 和 `$recrem` 驱动的 `delayed_<输入引脚>` 信号零延迟连接到对应输入，保留反相器、门级逻辑和 UDP。生成的功能视图仅用于逻辑验证。

`simulation.f` 使用 `models/ics55-9t.sv` 与原始 `models/IC055L_GPIO3P3V_CDG.v`。交付包的 `models/original/` 保留三份原始标准单元模型，用于来源核对。Icarus 可能提示 PDISDU 的 PAD 被当作双向端口，这是模型内可控上下拉开关引起的，框架在输入端用内部网络隔离。工艺回归覆盖 LVT 触发器和 ICG、SVT 扫描触发器及 SVT/HVT 反相器。

未来更换工艺库时，在 integration/libraries.json 中配置对应 Verilog 模型并使用不同依赖名；调整顶层工艺绑定和交付配置后重新验证。独立 User Kit 仓库不包含工艺模型、顶层约束或本页。

reference 的 soc_pkg.sv 在导出时从当前 config/memory.yml 重新生成，写入交付包 reference/generated/，无需先运行仿真；普通 reference 仿真生成物位于 integration/reference/build/generated/。生成包不会写回源码目录。

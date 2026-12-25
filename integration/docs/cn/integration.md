# 开发者网表集成

[English](../en/integration.md)

用户通过 [User Kit](https://github.com/openecos-projects/mpc-user-kit) 提交完整的 RTL tar 包。框架与用户宏分别进行后端实现。集成方负责统一命名、管理各宏的物理和时序视图，并完成版图合并。这里处理 RTL、信号网表和测试，导出的逻辑交付包不包含用户宏的 GDS、LEF 或 Liberty。

宏边界采用 [`mpc109-v1`](io-map.md)。RTL、测试台和信号网表的 `io_in`、`io_out`、`io_oe` 均为 `[108:0]`。未使用的输出与使能位补零，测试台同步扩展 `test_io_oe`。生成网表和导出包前先运行 Kit 的 `make export`。

导入格式 3 的 RTL 包时，框架从 `source/macro.json` 读取 RTL 源文件、头文件路径和编译宏，按 `SYNTHESIS=1` 重新展开并与 `rtl/design.sv` 比较。结果不一致时，请在 Kit 中确认综合分支并重新测试、导出。仅提供信号网表时无需 RTL 快照。

RTL、测试台和返回网表必须自包含。预检和组装会拒绝 `$readmemh`、`$readmemb`，因为外部初始化文件不随制品交付。请用 SystemVerilog 常量或 `case` 表达 ROM 内容。

随包测试必须至少一次在复位有效时让全部 109 位 `dut.io_oe` 为零，并在所有检查通过后调用 `$finish`。复位期间使能任何输出、未覆盖复位或事件队列提前耗尽都会导致复测失败。RTL 和返回网表共用该检查。

测试顶层须声明 `bit test_passed;`，最后一项检查通过后置 1，再调用 `$finish;`。用户 RTL 和返回网表不得调用 `$finish`、`$finish_and_return`、`$stop` 或 `$exit`。格式 3 归档的测试台会在不继承 `rtl.defines.SYNTHESIS` 的条件下重新展开，与随包测试逐项比对。若缺少完成标志或测试内容不符，请用固定版本的 Kit 重新测试并导出。

返回网表也会比对 `SYNTHESIS=1` 下的展开结果。若存在分歧，请核对信号网表，并在该槽位的 `netlist` 对象内设置 `"defines": {"SYNTHESIS": 1}`，保持与用户侧网表检查一致。

日常只维护一份 `integration/assembly.json`，将网表路径、可选 RTL 导出和槽位写在一起。示例见 `integration/assembly.example.json`：

```json
{
  "reference": true,
  "macros": [{
    "slot": 1,
    "netlist": "incoming/macro.v",
    "rtl_export": "exports/macro.tar"
  }]
}
```

输入路径相对这份 JSON 所在目录，必须位于该目录内。使用默认配置时，示例文件分别放在 `integration/incoming/` 和 `integration/exports/`。也可把整份配置放在团队交付目录，用 `ASSEMBLY=/path/to/assembly.json` 指定；后续命令使用同一参数。

```sh
make preflight
make integrate
make tapeout-export
# 使用交付目录内的配置
make preflight ASSEMBLY=/path/to/assembly.json
make integrate ASSEMBLY=/path/to/assembly.json
make tapeout-export ASSEMBLY=/path/to/assembly.json TAPEOUT_OUTPUT=dist/tapeout-rev2
```

`make preflight` 在临时目录中逐份检查提交，汇总槽位、接口、所选视图、UID 版本和依赖问题。不同项目可以使用同一顶层 `MacroTop`。有错误时返回非零状态。缺少功能测试的网表标为 `WARN`。预检不生成组装文件，不运行仿真或联合编译。

`make integrate` 按清单解析制品，生成候选文件，检查联合定义和顶层 lint，再运行随包边界测试。全部通过后替换组装目录。失败时保留上次组装，检查日志见 `build/logs/` 和 `build/macro-tests/`。命令不会改写输入清单。

`make lint`、`make integrate` 和 `make tapeout-export` 在顶层检查前，对每个 UID 实际选用的 RTL 或信号网表做一次逐引脚组合反馈检查。只有网表时也会执行。允许 `io_in[2]` 单向驱动 `io_out[1]`。如果输出使能时 `io_out[1]` 经组合逻辑依赖 `io_in[1]`，即使测试未触发该条件，检查也会报错。可在 `build/logs/lint-*/io-<UID>.log` 查看反馈路径。

检查依据展开后的输入引用确定回读位。动态下标、整条总线传递或无法确定的位选会保留全部引脚的检查。

| 配置项 | 默认与用途 |
| --- | --- |
| `macros` | 必填；空数组表示没有用户宏 |
| `reference` | 默认 true，启用 slot 0 的 reference |
| `format` | 默认 1，一般无需填写 |
| `slot` | 每个宏必填，取值 1..31，不能重复 |
| `netlist` | 单文件用字符串；多文件或编译条件用 sources/include_dirs/defines 对象 |
| `rtl_export` | 可选，原 User Kit 的 RTL tar；自动读取 UID、cell、说明、依赖和测试 |
| `uid`、`cell` | 有 rtl_export 时省略；否则从原 artifact.json 填写。显式填写时必须与导出一致 |
| `view` | 有网表时默认 netlist；只有 rtl_export 时默认 rtl。可设 rtl 排查问题 |
| `describe` | 可选；默认沿用 RTL 导出的说明 |
| `dependencies` | 可选，列出额外外部库；与统一默认库及 RTL 导出的依赖取并集 |

只有网表、没有原 RTL 包时也能接入，例如：

```json
{
  "macros": [{
    "slot": 1,
    "uid": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "cell": "UartMacro",
    "netlist": {"sources": ["incoming/macro.v"], "include_dirs": ["incoming/include"]}
  }]
}
```

此时明确输出 `STRUCTURAL CHECK ONLY`，表示已检查接口和结构，未运行宏的功能测试。有 RTL 包时会对包中提供的 RTL／网表视图运行边界测试；同一制品在多个槽位只测一次。测试覆盖取决于所提供的测试。只有 RTL 时可先省略 netlist 完成逻辑集成；后续补上网表后默认切换到 netlist。

同一 UID 可在多个槽位重复使用同一制品和视图。用户保留 `MacroTop`。集成方在联合编译前统一命名，保证同一宏的 RTL、测试、网表及物理和时序视图一致。组装工具检查定义冲突，保留硬宏网表中的名称。若同时提供 RTL 包和网表，两者的顶层名必须相同。

RTL 视图只在构建副本中隔离内部 module、interface 和 package。顶层名及原始提交保持不变。用户交付格式为 3，类型为 `rtl-export`。出现接口错误时核对提示中的实际和预期接口，按 [Kit 固定版本](../../mk/common.mk) 重新导出。

外部模型统一配置在 `integration/libraries.json`，路径相对主仓库。`default_dependencies` 已设为 `["ics55-9t-basic"]`，每个宏无需重复填写 9T 库。额外库在 libraries 中登记并由宏的 dependencies 引用；原 RTL 导出的依赖自动继承，必须找到同名且摘要一致的模型。库名必须唯一，多个库不能重复声明单元。更换工艺默认库时修改这份统一配置。

生成内容位于 `build/assembly/`：`FrameMacroInstances.svh` 直接实例化宏；`simulation.f` 包含选定视图和功能模型；`synthesis.f` 对网表宏使用黑盒接口；`assembly.lock.json` 记录实际槽位、版本、cell、视图、参考固件频率、[共享 PLL](pll.md) 版本及库摘要，自动生成，无需填写。文件清单使用 `-F`，路径相对清单自身。

`make assemble` 仅生成上述组装文件，`make lint` 运行逐引脚和顶层检查，`make assembly-test` 仅测试当前配置中的宏，`make macro-test ARTIFACT=<完整摘要>` 单独测试已保存制品。日常使用 `make integrate`。框架维护使用 `make regression`，工艺绑定或交付工具变更还需 `make technology-test`。

普通顶层 lint 的 slot 0 使用轻量 reference 占位。完整 reference 仿真使用 `make reference-test`；正式 CX55 逻辑交付使用 `make tapeout-export`，自动包含真实 reference、工艺 IO、ICG、功能模型和约束模板，见 [CX55 顶层交付](tapeout.md)。

`build/macros/<摘要>/` 是不进 Git 的可重建制品存储。同样内容重复运行不会创建新版本。内部存储保留原网表和可选 RTL tar，提交 assembly.json 与 libraries.json；新环境可重新生成。用户通过独立 User Kit 仓库完成设计接入，其文档站仅描述用户流程；公开主仓库提供开发者集成工具和文档。

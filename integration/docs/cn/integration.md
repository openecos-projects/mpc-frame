# 开发者网表集成

[English](../en/integration.md)

用户层完成接入、仿真和 RTL 导出；团队后端完成各宏后，集成层接收信号网表并生成 FrameTop。GDS、LEF、Lib 等数据由团队后端独立管理，在 FrameTop 的后端阶段使用，不流入本框架。

宏边界采用 [`mpc73-v1`](io-map.md)。RTL、测试台和信号网表的 `io_in`、`io_out`、`io_oe` 均为 `[72:0]`。未使用的输出与使能位补零，测试台同步扩展 `test_io_oe`。生成网表和导出包前先运行 Kit 的 `make check export`。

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
make integrate
make tapeout-export
# 使用交付目录内的配置
make integrate ASSEMBLY=/path/to/assembly.json
make tapeout-export ASSEMBLY=/path/to/assembly.json TAPEOUT_OUTPUT=dist/tapeout-rev2
```

`make integrate` 依次校验网表接口、定义冲突和依赖，保存不可变制品，生成 FrameTop 的直接实例与文件清单，执行顶层 lint，再运行随宏提供的边界测试。它不会改写 assembly.json。输入校验失败时保留上一次生成结果；lint 或测试失败会返回失败，日志用于定位问题。

| 配置项 | 默认与用途 |
| --- | --- |
| `macros` | 必填；空数组表示没有用户宏 |
| `reference` | 默认 true，启用 slot 0 的 reference |
| `format` | 默认 1，一般无需填写 |
| `slot` | 每个宏必填，取值 1..127，不能重复 |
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

同一 UID 的不同版本或不同视图不能混用。用户导出保留源码名称；不同硬宏必须在后端前确定不同顶层名，保持网表和团队管理的物理／时序视图一致。团队综合应展平普通 RTL 层次，保留的子模块或黑盒须避免重名。集成层检查顶层、残留层次、框架及库定义冲突，硬宏网表不自动改名；同一宏可重复实例化，公共标准单元库只加载一次。

RTL fallback 仅在集成层 build 副本中隔离内部 module/interface/package，保留宏顶层名，用户交付包不变。该副本同时用于日常组装和 tapeout-export。新交付格式为 3，不含 renames；仍可读取格式 2 的旧包，保留旧顶层及网表名称。

外部模型统一配置在 `integration/libraries.json`，路径相对主仓库。`default_dependencies` 已设为 `["ics55-9t-basic"]`，每个宏无需重复填写 9T 库。额外库在 libraries 中登记并由宏的 dependencies 引用；原 RTL 导出的依赖自动继承，必须找到同名且摘要一致的模型。库名必须唯一，多个库不能重复声明单元。更换工艺默认库时修改这份统一配置。

生成内容位于 `build/assembly/`：`FrameMacroInstances.svh` 直接实例化宏；`simulation.f` 包含选定视图和功能模型；`synthesis.f` 对网表宏使用黑盒接口；`assembly.lock.json` 记录实际槽位、版本、cell、视图、参考固件频率、[共享 PLL](pll.md) 版本 及库摘要，自动生成，无需填写。文件清单使用 `-F`，路径相对清单自身。

`make assemble` 仅生成上述组装文件，`make lint` 仅生成并检查顶层，`make assembly-test` 仅测试当前配置中的宏，`make macro-test ARTIFACT=<完整摘要>` 单独测试已保存制品。这些是排查问题的入口；日常使用 `make integrate`。框架维护使用 `make regression`，工艺绑定或交付工具变更还需 `make technology-test`。

普通顶层 lint 的 slot 0 使用轻量 reference 占位。完整 reference 仿真使用 `make reference-test`；正式 CX55 逻辑交付使用 `make tapeout-export`，自动包含真实 reference、工艺 IO、ICG、功能模型和约束模板，见 [CX55 顶层交付](tapeout.md)。

`build/macros/<摘要>/` 是不进 Git 的可重建制品存储。同样内容重复运行不会创建新版本。内部存储保留原网表和可选 RTL tar，提交 assembly.json 与 libraries.json；新环境可重新生成。用户通过独立 User Kit 仓库完成设计接入，其文档站仅描述用户流程；公开主仓库提供开发者集成工具和文档。

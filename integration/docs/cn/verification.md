# 验证流程

[English](../en/verification.md)

用户提交采用 `MacroTop` 的完整 RTL 包。集成方分别实现框架和用户宏，管理物理视图及版图合并。本页列出各项检查的覆盖范围。

| 验证范围 | 验收入口 |
| --- | --- |
| 批量预检、同名独立提交、槽位错误和 UID 冲突 | manifest-test |
| 错误网表阻止组装替换与交付、无功能测试时的交付标记 | technology-test |
| 固定五端口、名称隔离、参数限制、UTF-8 与库路径稳定性 | manifest-test |
| 公共工具导出的 RTL 包与集成层兼容性 | macro-e2e-test, kit-test |
| 网表独立测试、单配置接入、输入校验失败保留生成物 | manifest-test、macro-e2e-test |
| 原 RTL 可选复用、无测试时明确仅结构检查 | manifest-test、integrate |
| 两个测试宏的同名内部模块、稀疏槽位、重复实例覆盖全部 31 个用户槽位 | macro-e2e-test |
| interface 端口隔离、输入失败回滚与目录保护 | manifest-test、macro-e2e-test |
| 时钟／复位／IO、reference boot/UART/GPIO/PSRAM | regression |
| 槽 0 单独运行、UART 接管与硬接线恢复、综合网表首条 XIP 命令 | reference-test、technology-test、mapped-reference-test |
| [109 位 IO](io-map.md)、独立选槽与 PLL 引脚、配置冻结、同脚反馈与争用 | kit-test、user-pll-test、io-contention-test |
| [共享 PLL、硬接线配置、用户 IO 隔离、多频点、失钟隔离](pll.md) | pll-preset-test、user-pll-test、pll-test、kit-test、regression |
| [UART 管理核、优先级、超时、硬件屏蔽与主机协议](control-plane.md) | management-rom-check、management-test、technology-test |
| [管理核 ROM](ecc.md) 的镜像、256 字同步读取、反压、原始编译器模型与综合网表 | management-rom-check、management-rom-test、management-core-test、management-rom-compiler-test、mapped-reference-test |
| ICsprout55 四态 pad、时钟门、复用器、PSRAM 译码与首条 XIP 命令 | technology-test |
| [FrameTop 综合、物理实现与质量检查](ecc.md) | ecc-check, ecc-synth, ecc-drc, ecc-audit, ecc-backend, ecc-status, ecc-resume, ecc-signoff |
| [独立复用器五角评估](mux-ppa.md) | mux-ppa |
| 开发者双语文档、提交内容检查 | docs-check、source-tree-check |

用户只维护 macro.json，默认值无需重复填写。集成层只维护 assembly.json 的输入、槽位和可选视图；libraries.json 统一配置默认工艺库。make integrate 完成生成、lint 和宏测试；完整框架回归是维护入口。artifact.json、prepared.json、assembly.lock.json 与 tapeout.lock.json 均为自动产物。

提交前先暂存变更，再运行 `make source-tree-check`。此检查读取 Git 暂存区，拒绝生成目录、缓存、导出包、测试日志、本地环境及外部宏输入；使用 `git add -f` 加入的文件也会检查。存档启动镜像，按精确路径允许提交。

本地与 CI 的工具基线为 Python 3.12、pyslang 12.2.0 和 Verilator 5.050。回归日志写入 build/logs/ 和 build/reference-logs/，需要长期保存时归档到仓库外。

用户模板的初始化、波形、RTL 导出、并发恢复和文档站测试由独立 User Kit 仓库的 CI 执行。更新公共工具依赖时，应同时验证两个仓库。

工艺测试使用 Icarus Verilog 12.0 或 14.0 开发版，可通过 `IVERILOG` 和 `VVP` 选择。验证 reference 软件需要 RISC-V GCC。详见[参考仿真](../../reference/docs/verilator.md)。

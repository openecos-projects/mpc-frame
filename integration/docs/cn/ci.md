# 维护者 CI

[English](../en/ci.md)

Python 3.12、pyslang 12.2.0 和 Verilator 5.050 是自动验收基线。私有工作区另外安装 PyYAML，用于 reference 配置与交付包生成；make setup 已包含。

- source-check：Git 暂存区生成物检查、契约／包校验单元测试、双语文档与相对链接检查，以及 diff 检查。
- frame-regression：当前 assembly 宏的边界测试、核心控制、IO 争用、公开 RTL 导出流程、同名设计隔离、RTL／网表和 127 槽位集成；另安装 Icarus Verilog，运行真实 CX55 模型与迁移后交付包测试。
- reference-regression：完整 reference 测试，另需 RISC-V 工具链。
- User Kit：独立目录验证、干净白名单导出、可选发布到另一个仓库。
- Documentation Pages：仅生成并发布用户层页面，站点主题不包含私有框架组件。

日常接入宏使用 `make integrate`。维护框架时使用 `make regression-fast` 或 `make regression`；工艺绑定和后端导出改动还需运行 `make technology-test`。单独诊断 reference 时使用 `REFERENCE_TEST=boot`、`REFERENCE_TIMEOUT=600`、`TRACE=1`。

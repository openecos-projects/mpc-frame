# 维护者 CI

[English](../en/ci.md)

Python 3.12、pyslang 12.2.0 和 Verilator 5.050 是自动验收基线。集成工作区另外安装 PyYAML，用于 reference 配置与交付包生成；make setup 已包含。

- `source-check` 检查 Git 索引、双语文档、相对链接及 diff。
- `frame-regression` 运行 `make regression-fast`、工艺模型测试和 `make pll-test kit-test`。固定模板覆盖直通、BP、倍频、重复槽位、独立配置引脚和 UART 小核接管及硬件回退、RTL 位 1 和 72 的同引脚反馈负例及参考设计共享。网表用例验证跨引脚单向连接可以通过，并检查集成和导出都能拒绝条件反馈，覆盖有、无 RTL 包两种情况。 CI 为 `pll-test` 和 `kit-test` 指定 `USER_PAD_UART_TICKS=64`，仅加速用户槽工艺 IO 测试台内的管理串口。单独运行时默认每位 434 个板钟。`management-test` 仍以 434 拍验证接管、超时与硬件屏蔽。两种模式使用相同的 50 MHz 板钟、PLL 配置、启动时序和检查条件。
- `reference-regression` 用 RISC-V 工具链执行 `make management-rom-check`，并在仅装载槽 0 的默认组装下验证 50 MHz 板钟与 100 MHz PLL 对应的参考固件。

独立 [mpc-user-kit 仓库](https://github.com/openecos-projects/mpc-user-kit) 自行运行 User Kit CI 和 Documentation Pages：前者验证工具单元测试和临时项目中的初始化、仿真、波形、RTL 导出及清理；后者构建双语用户文档，PR 只构建，main 更新后部署到[用户文档站](https://openecos-projects.github.io/mpc-user-kit/)。主仓库只运行上述三个集成 CI 作业，不复制或发布 User Kit。

日常接入宏使用 `make integrate`。维护框架时使用 `make regression-fast` 或 `make regression`；工艺绑定和后端导出改动还需运行 `make technology-test`。单独诊断 reference 时使用 `REFERENCE_TEST=boot`、`REFERENCE_TIMEOUT=600`、`TRACE=1`。

source-check 必须在全新克隆中直接通过，无需先生成 build。交付包测试使用各自的系统临时目录，运行后自动清理。

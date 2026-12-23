# MPC Frame 开发者工作区

[English](README.en.md)

本仓库面向框架开发者，负责批量接收宏的信号网表、验证接口、生成 FrameTop，并导出团队后端使用的 RTL 和 filelist。主仓库保持 Public。用户模板、宏导出工具和用户文档在独立的 [mpc-user-kit 仓库](https://github.com/openecos-projects/mpc-user-kit) 维护，接入说明见[用户文档站](https://openecos-projects.github.io/mpc-user-kit/)。

```sh
make setup
# 本地联合开发：make setup MACRO_TOOLS=../mpc-user-kit
# 将网表放入 integration/incoming/，编辑 integration/assembly.json
make integrate
make tapeout-export
```

`make setup` 从含固定提交的相邻 `../mpc-user-kit` Git 仓库或 GitHub 安装同一版本。显式指定 `MACRO_TOOLS` 可使用本地工作树。按[发布检查](integration/docs/cn/maintainer-release.md)单独验证 GitHub 安装。

准备好 [ECC 和 ICsprout55 环境](integration/docs/cn/ecc.md)后，运行 `make ecc-drc ECC_RUN=chip-drc` 可从综合做到填充后 DEF 的内置 DRC。查看 `build/ecc/chip-drc/drc-summary.json` 获取检查结果及版图路径。

SoC 固定集成一颗[共享 PLL](integration/docs/cn/pll.md)，`make setup` 自动准备并校验原始模型。用户只接 `clock`。复位时驱动 `user_io[6:0]` 选槽、`user_io[72:60]` 选择板钟直通 50 MHz、BP 25 MHz 或整数倍频，释放时交还两组引脚，用户有 [73 位双向 IO](integration/docs/cn/io-map.md)。`REFERENCE_PLL=1` 让参考固件和仿真采用 100 MHz。实板由引脚决定。

```text
integration/
  assembly.json          宏输入、槽位和可选视图
  libraries.json         工艺功能模型及默认依赖
  backend/               ECC 工程、时序和 IO 环配置
  rtl/                   FrameTop、时钟复位和 IO 控制
  scripts/               集成、流片导出与回归工具
  tests/                 框架和宏包兼容性测试
  reference/             reference SoC 与软件回归
  technology/            IO、标准单元模型与后端约束
  docs/                  开发者双语文档
scripts/                 源码检查、文档检查和清理工具
build/                   可重建的组装缓存和测试结果（不提交）
dist/                    顶层交付包（不提交）
```

根目录 Makefile 是开发者入口。使用 `make` 查看命令；`make clean-dry-run` 预览清理，`make clean` 清除构建和缓存，保留输入、交付包及工具。提交前运行 `git add -A` 和 `make source-tree-check docs-check`。本仓库不维护 User Kit 发布分支，也不向用户仓库同步文件。

[集成指南](integration/docs/cn/integration.md) · [CX55 顶层交付](integration/docs/cn/tapeout.md) · [验证](integration/docs/cn/verification.md) · [生成文件管理](integration/docs/cn/generated-files.md) · [仓库维护](integration/docs/cn/maintainer-release.md) · [IO 复用器 PPA](integration/docs/cn/mux-ppa.md) · [ECC 后端](integration/docs/cn/ecc.md) · [管理寄存器方案评估](integration/docs/cn/control-plane.md)

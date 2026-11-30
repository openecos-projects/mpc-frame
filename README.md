# mpc-frame 私有集成工作区

[English](README.en.md)

本仓库维护芯片顶层和多个 macro 的集成。用户获得单独导出的 **User Kit**，接入设计、完成 Verilator 仿真并导出 RTL，之后交给团队后端工具。私有层接收宏的信号网表，批量自动生成 FrameTop；宏的物理数据在团队顶层后端流程中使用，不进入框架。

```sh
make setup
make export-user-kit
# 编辑 integration/assembly.json
make integrate
make tapeout-export
```

```text
user-kit/                 公开、可独立使用的单宏开发工程
  rtl/ tests/ scripts/    用户 RTL、测试与工具
  docs/cn/ docs/en/       公开接口、仿真和 RTL 导出文档
integration/              私有集成实现
  rtl/                    FrameTop、时钟、复位、IO mux 与 reference 适配
  scripts/ mk/            导入、组装和回归入口
  tests/                  契约测试、顶层测试和测试夹具
  reference/              完整 reference SoC 工程
  technology/cx55/         私有 IO／标准单元模型、来源记录与时序模板
  docs/cn/ docs/en/       私有集成、维护和验收文档
  assembly.json           唯一集成计划：输入、槽位与可选视图
  assembly.example.json   最小接入示例
  libraries.json          外部库配置
scripts/                  仓库维护、User Kit 导出与 CI 工具
  config/user-kit.json    导出文件与公开文档的唯一白名单
  docs-site/              公开文档站主题与构建依赖
build/                    可重建缓存、宏制品、测试日志与文档预览（不进 Git）
dist/                     顶层交付包和公开 User Kit 导出（不进 Git，clean 保留）
```

根目录只保留一个 `Makefile` 作为维护入口；用户入口是 `user-kit/Makefile`。使用 `make` 查看命令，`make clean-dry-run` 预览清理计划；`make clean` 清除 build、reference／用户层构建目录和 Python 缓存，保留 dist、输入、源码和工具环境。提交前运行 `git add -A` 和 `make source-tree-check`，检查暂存区没有构建输出或本地输入。

用户在默认 `MacroTop` 接口处适配一次。RTL 导出保留 module/interface/package 原名；提交后端前确定唯一的宏顶层名，并同步修改 RTL、测试和 macro.json.top。私有层仅为 RTL fallback 的内部定义生成隔离副本，宏顶层和最终网表保持后端名称。

[生成文件管理](integration/docs/cn/generated-files.md) · [私有集成指南](integration/docs/cn/integration.md) · [CX55 顶层交付](integration/docs/cn/tapeout.md) · [RTL 导出](user-kit/docs/cn/macro-export.md) · [验证流程](integration/docs/cn/verification.md) · [发布配置](integration/docs/cn/maintainer-release.md)

集成仓库仅向团队开放；用户通过独立 User Kit 仓库访问公开内容。配置独立目标仓库及发布凭据后，main 上与 User Kit 有关的变更会在 CI 验证通过后自动发布；PR 只验证。

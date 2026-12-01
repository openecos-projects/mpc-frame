# 仓库维护与发布

[English](../en/maintainer-release.md)

`mpc-frame` 和 `mpc-user-kit` 都是 Public 仓库，各自维护独立源码和历史。`mpc-frame` 面向开发者，负责接收宏网表、集成 FrameTop 和导出顶层交付；`mpc-user-kit` 是用户的源码入口，包含设计模板、验证与导出工具、用户测试及双语用户文档。仓库拆分用于区分维护职责，不是访问控制边界。

User Kit 的模板、工具、测试和用户文档直接在 [mpc-user-kit](https://github.com/openecos-projects/mpc-user-kit) 的 `main` 开发。其 CI 验证源码和模板流程，Documentation Pages 在文档变更合入 `main` 后部署到[用户文档站](https://openecos-projects.github.io/mpc-user-kit/)。`mpc-frame` 只运行源码检查、集成回归和 reference 回归；其旧 Pages 站点已下线，不会重新发布用户文档。

两个仓库共用的宏包契约只在 User Kit 的 `src/mpc_macro` 实现。`integration/mk/common.mk` 中的 `MACRO_TOOLS` 固定到已验证的 User Kit 提交，避免 User Kit 更新未经验证就影响集成。修改共用工具后，先验证并推送 User Kit，再更新该固定提交，在 `mpc-frame` 运行完整回归并提交：

```sh
# 在 mpc-frame；GPU 工作站可用本地 User Kit checkout 避免 GitHub HTTPS 依赖下载
make setup MACRO_TOOLS=../mpc-user-kit
make docs-check manifest-test
make regression
make technology-test
git add -A
make source-tree-check
git diff --cached --check
```

只改 User Kit 用户文档或模板时，不需要更新 `mpc-frame`。只改集成层时，不需要触发或发布 User Kit 文档。新代码分别推送到对应仓库的 `main`，并确认各自 CI 通过；只有 User Kit 仓库拥有用户文档 Pages 工作流。

旧的 `release/user-kit` 分支和主仓库 Pages 发布入口已移除。主仓库保留开发者 README 与集成文档；用户接入说明统一维护在独立 User Kit 文档站。无需配置跨仓库发布 token，也不再同步或镜像两个仓库的源码。

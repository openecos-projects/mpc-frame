# 仓库维护与发布

[English](../en/maintainer-release.md)

两个仓库各自维护源码和历史。mpc-frame 保持 Public，作为开发者集成仓库；mpc-user-kit 是用户直接 clone 的独立源码仓库，包含模板、工具、测试、用户文档与 Pages 工作流。User Kit 的修改直接提交到自己的 main；这里不再导出或镜像发布 User Kit，也不维护 release/user-kit 分支。

公共宏包契约只有一份实现：User Kit 中的 src/mpc_macro。集成层通过安装 mpc-macro 包使用它。integration/mk/common.mk 的 MACRO_TOOLS 固定 Git 提交，避免 User Kit 的 main 更新自动影响集成。联合开发可运行 `make setup MACRO_TOOLS=../mpc-user-kit`；验证完成后将默认依赖更新为已发布的不可变提交。

首次建立远端时，先创建并推送独立 User Kit 仓库的 main，再检查这里的 MACRO_TOOLS 地址和提交是否可获取，最后推送集成仓库。新 User Kit 仓库从自己的首次提交开始，不能用主仓库分支或 Git 历史作为发布源。远端地址改变时同步修改依赖地址。User Kit 的 Pages 在其仓库 Settings → Pages 中选择 GitHub Actions；主仓库不配置用户文档站或跨仓库写入 token。

每次提交前运行：

```sh
make setup
make docs-check manifest-test
make regression
make technology-test
git add -A
make source-tree-check
git diff --cached --check
```

CI 在 main 的 push、PR 和手动触发时运行源码检查、集成回归和 reference 回归。保护 main 时要求这些检查通过。生成物、交付输入、工具环境不进入提交；验收记录保存在仓库外。

若远端曾保留 release/user-kit，先确认用户已迁到新仓库，再由维护者删除该远端分支。删除发布配置不会自动删除已存在的远端分支或历史。主仓库保持 Public，仓库拆分用于区分维护职责和用户入口，不作为访问控制边界。旧主仓库 Pages 需在 Settings → Pages 中下线，避免继续展示已删除分支和旧流程；删除工作流文件不会自动撤掉已部署的网站。

# 仓库维护与发布

[English](../en/maintainer-release.md)

[mpc-user-kit](https://github.com/openecos-projects/mpc-user-kit) 维护模板、宏工具、测试和[双语用户文档](https://openecos-projects.github.io/mpc-user-kit/)。`mpc-frame` 维护接收、FrameTop 组装、参考设计及 ECC 入口。两者均为公开仓库。共享包契约由 Kit 的 `src/mpc_macro` 实现。

## 联合开发

[common.mk](../../mk/common.mk) 的 `KIT_COMMIT` 指定完整 SHA。`make setup` 查找含该提交的 `../mpc-user-kit`，从其 Git 历史安装固定版本。找不到时从 GitHub 获取同一提交。显式使用 `make setup MACRO_TOOLS=../mpc-user-kit` 可试验未提交代码。`make kit-test` 始终从固定提交提取模板。

## 发布检查

1. 先验证 Kit，在非默认分支或候选标签保留可下载的提交。确认 Frame 引用最终 SHA。需要更新锁定的模板测试时也要更新该引用。
2. 在干净的 Frame 克隆运行以下命令。显式指定 GitHub，确认没有借用同机仓库。核对两个候选提交对应的 CI。
3. 验证同一个格式 3 的用户包能在多种时钟下运行，确认导出和组装均拒绝 `clock` 字段，复位期间的选择与交付说明一致。核对工艺模型、网表和目标频率。
4. 升级全部接收端后，再切换 Kit 默认导出和 Pages。回退时先暂停新包导出，保留能接收已提交包的接收端直至处理完成。

```sh
unset MACRO_TOOLS
export KIT_REPO=https://github.com/openecos-projects/mpc-user-kit.git
make setup
make source-tree-check docs-check manifest-test
make pll-verify
make technology-test pll-test kit-test
make regression
make reference-test REFERENCE_PLL=1
make reference-kit-test REFERENCE_PLL=1
git diff --check
```

硬件输入变更还需运行 [ECC 检查](ecc.md)。保留具体 SHA、组装、工具与工艺输入、完整报告和失败记录。所有模式的物理验收范围均为含抽象 PLL 的填充 DEF。

## 分发范围

仅发布核对过许可和来源的源码。保留第三方原始声明，明确项目自身的许可条件。`make pll-setup` 按固定版本下载视图。上游 [PLL 许可](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L7)待定。公开分发排除本地工具、下载缓存、用户包、ECC 工作区及包含模型的[生成交付目录](tapeout.md)。不要将仿真、内置 DRC 或合并完整性表述为代工厂签核。

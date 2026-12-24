# 仓库维护与发布

[English](../en/maintainer-release.md)

[mpc-user-kit](https://github.com/openecos-projects/mpc-user-kit) 维护模板、宏工具、测试和[双语用户文档](https://openecos-projects.github.io/mpc-user-kit/)。`mpc-frame` 维护接收、FrameTop 组装、参考设计及 ECC 入口。两者均为公开仓库。共享包契约由 Kit 的 `src/mpc_macro` 实现。

## 联合开发

[common.mk](../../mk/common.mk) 的 `KIT_COMMIT` 指定完整 SHA。`make setup` 查找含该提交的 `../mpc-user-kit`，从其 Git 历史安装固定版本。找不到时从 GitHub 获取同一提交。显式使用 `make setup MACRO_TOOLS=../mpc-user-kit` 可试验未提交代码。`make kit-test` 始终从固定提交提取模板。

## 发布检查

在干净的克隆中指定 GitHub 作为 Kit 来源。检查安装版本和接口 `mpc73-v1`，使用同一个格式 3 导出包验证直通、BP 和倍频。核对复位配置、交付清单、工艺模型和目标频率，检查两个仓库的 CI 结果。

```sh
unset MACRO_TOOLS
export KIT_REPO=https://github.com/openecos-projects/mpc-user-kit.git
make setup
make source-tree-check docs-check preflight
make pll-verify
make technology-test kit-test
make regression
make reference-test REFERENCE_PLL=1
make reference-kit-test REFERENCE_PLL=1
git diff --check
```

硬件输入变更还需运行 [ECC 检查](ecc.md)。保留具体 SHA、组装、工具与工艺输入、完整报告和失败记录。所有模式的物理验收范围均为含抽象 PLL 的填充 DEF。

## 分发范围

仅发布核对过许可和来源的源码。保留第三方原始声明，明确项目自身的许可条件。`make pll-setup` 按固定版本下载视图。上游 [PLL 许可](https://github.com/openecos-projects/ics55_ecos_pll/blob/ada5bed6c7997c6737af173830a23ab1b43caf19/README.md#L7)待定。公开分发排除本地工具、下载缓存、用户包、ECC 工作区及包含模型的[生成交付目录](tapeout.md)。不要将仿真、内置 DRC 或合并完整性表述为代工厂签核。

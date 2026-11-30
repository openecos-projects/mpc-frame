# User Kit 发布

[English](../en/maintainer-release.md)

`scripts/config/user-kit.json` 是文件与文档白名单。`make export-user-kit` 输出 `dist/user-kit/`，只含单宏工具、模板、双语用户文档（若存在 LICENSE 则一并复制）；不复制 Git 历史、用户生成文件、FrameTop、reference、槽位清单或私有脚本。文档站使用同一份 pages 白名单，公开文档源位于 user-kit/docs/。

`.github/workflows/user-kit.yml` 在 main 上与 User Kit、导出入口、编译工具安装或发布脚本有关的变更后自动运行。PR 只验证；main push 验证通过后自动发布到独立 User Kit 仓库。手动触发时，publish 默认 false，勾选后才执行发布。main 发布不会被后续运行中途取消；PR 验证仍会取消过时运行。

CI 先检查 Git 暂存区没有生成物，再用临时本地 Git 仓库测试发布脚本，再导出 Kit，验证 init、doctor、check、trace、export，最后重新导出干净版本并上传 macro-user-kit artifact。publish job 只下载这份已测试 artifact，不会再次导出其他版本。缺少配置时发布 job 明确报错，导出 artifact 仍可下载。

首次启用按以下顺序操作：

1. 将源集成仓库设为私有并限制团队访问，然后再推送私有集成源码。代码中的目录划分不会自动改变 GitHub 可见性。
2. 创建独立 User Kit 仓库，初始化 main 分支（例如添加 README），供用户 clone。
3. 在源仓库的 Actions Variables 中设置 USER_KIT_REPOSITORY，值为 owner/repo。
4. 在源仓库的 Actions Secrets 中设置 USER_KIT_TOKEN；凭据需有目标仓库 Contents: read and write 权限。默认 GITHUB_TOKEN 不用于跨仓库推送。目标 main 的规则需允许发布身份直接推送。
5. 本地暂存源码后运行 make source-tree-check，提交分支并创建 PR。源 main 的合并规则应要求 CI 和 User Kit 导出测试通过，再合并。
6. 合并后查看 Actions 的 User Kit 工作流，确认 export-and-test 和 publish 成功。也可在 main 手动触发并勾选 publish。

publish job 只等待同一工作流的 export-and-test，不自动等待独立的 CI 工作流；完整回归通过的要求应由源 main 的合并规则落实。

目标必须与源仓库不同。scripts/ci/publish_user_kit.sh 检查 artifact 中没有私有目录和生成物，刷新目标 main 后同步导出文件，删除目标中已撤下的文件，并创建普通提交。提交信息记录源 SHA；相同内容不重复提交。目标仓库保留自己的历史，不引入私有仓库父提交，也不 force push。发布期间目标出现并发更新时，普通推送失败，不覆盖对方提交。

用户 clone 独立目标仓库。该仓库内容由 CI 镜像维护，直接修改的文件可能在下次同步时被覆盖或删除；源码修改应回到源仓库 user-kit/。仓库创建、可见性、凭据和分支规则由维护者在 GitHub 配置。

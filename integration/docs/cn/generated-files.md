# 生成文件管理

[English](../en/generated-files.md)

源码、交付输入、可重建缓存和导出结果各有固定位置。不要把唯一一份输入或准备交付的文件放在 build 中。

| 位置 | 内容 | make clean |
| --- | --- | --- |
| integration/、scripts/ | 源码、测试、工具、配置、文档和工艺模型 | 保留 |
| integration/incoming/、integration/exports/ | 外部网表及原 RTL 包，内部存储保留原件 | 保留；不进 Git |
| build/assembly/、build/macros/ | 直接实例、文件清单、锁文件、规范化宏缓存 | 删除，可从 assembly.json 及输入重建 |
| build/ 下其他目录 | 测试二进制、波形、日志、中间数据 | 删除 |
| integration/reference/build/ | reference 软件、仿真与生成的 soc_pkg.sv | 删除 |
| dist/tapeout/ | 默认顶层交付包 | 保留 |
| .venv/、.tools/ | 安装的依赖和工具链 | 保留 |
| 源码树中的 __pycache__/ | Python 字节码缓存 | 删除，不跟随目录软链接 |

```sh
make clean-dry-run
make clean
# 清理后，按需要重新生成
make integrate
```

清理前停止仿真、导出、构建进程。需要长期保留的验收日志先归档到仓库外。clean 使用固定目录清单，不执行 git clean；不会删除宏输入、配置、用户 UID、标准单元模型、预置 bootrom 或导出结果。目标本身为软链接时只删除链接；目标的父目录是软链接时拒绝清理，避免越界。

默认交付输出位于 dist；tapeout-export 不覆盖已有目录，新版本使用 `TAPEOUT_OUTPUT=dist/tapeout-rev2`。自定义到 build 下的输出属于临时结果；正式交付请使用 dist。清理发现 build 直属子目录中有 tapeout.lock.json 时会报错，先将该交付目录移至 dist 或仓库外备份。

宏缓存位于 build/macros，可由 assembly.json 和原网表／RTL 包通过 make integrate 重建。生成目录和外部输入目录由 .gitignore 排除。

自定义 `ASSEMBLY_OUTPUT` 必须位于 build 下并与 build/macros 分开。首次使用空目录。已有组装目录只能存放锁文件对应的生成内容。更新前和发布时都会检查目录，遇到额外文件、子目录或软链接时停止。请将原始 tar、网表、头文件和清单放在输出目录之外，避免把生成文件作为下一次组装的输入。


make 入口设置 PYTHONDONTWRITEBYTECODE=1，减少源码树中的 Python 缓存。手工执行 Python 或 compileall 仍可能产生缓存，可用 clean 清理。

## 提交检查

`git add -A` 后运行 `make source-tree-check`。检查对象是 Git 暂存区，不依赖工作区是否仍有对应文件；已跟踪的文件即使命中 .gitignore，或通过 git add -f 加入，也会被拒绝。根目录 build/dist、任意层级的构建目录、工具安装、波形、日志、网表交付元数据、物理后端产物及临时文件都不应提交。CI 使用同一检查。

两个固定启动镜像 `integration/reference/sw/bootrom/hello/retrosoc_fw.bin` 和 `integration/reference/sw/bootrom/uart_poll/uart_poll.bin` 是存档输入，当前软件回归从源码构建，允许按精确路径提交。第三方 RTL、原始 ICsprout55 模型和 IP 手册也是输入；它们不同于本地编译、仿真及后端生成物。其他新固件输出放入 integration/reference/build/。

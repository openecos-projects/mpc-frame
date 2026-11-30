# 参考固件

[English](README.en.md)

`sw/ecos/` 保存参考 SoC 的 BSP、UART/GPIO 驱动和 hello、uart_poll、gpio、psram 测试程序。构建使用仓库内源码和 RISC-V 工具链，不依赖外部 SDK。

## 构建

从主仓库根目录执行：

```sh
make -C integration/reference/sw info
make -C integration/reference/sw list
make -C integration/reference/sw APP=hello CROSS_COMPILE=riscv64-unknown-elf-
```

默认 ISA 为 `-march=rv32im -mabi=ilp32`。工具配置位于 `sw/ecos.mk`；`sw/Makefile` 选择应用、驱动、启动代码和链接脚本。支持 `LINK_TARGET=xip` 或 `mem`，默认 xip。

`sw/ecos/board.h` 定义板级地址；`sw/ecos/start.S` 和 `sw/ecos/sections.lds` 提供公共启动及链接代码。应用目录中的同名文件可以覆盖公共版本。

## 输出和回归

生成的 ELF、BIN、反汇编、map 和配置头文件均写入 `integration/reference/build/sw/mpc-soc/<app>/`。仿真使用原始 `.bin`，不使用 ELF 容器。

主仓库 `make reference-test` 读取 `integration/reference/tests.json`。boot 和 uart 使用 `sw/bootrom/` 中的固定输入镜像；gpio 和 psram 从源码构建后仿真。固定镜像由 tests.json 唯一描述，不需要额外的单镜像测试清单。

```sh
make reference-test REFERENCE_TEST=psram
make reference-sim REFERENCE_IMAGE="$(pwd)/integration/reference/build/sw/mpc-soc/hello/hello.bin"
```

自定义 `REFERENCE_IMAGE` 建议使用绝对路径。PSRAM 测试内容见[测试说明](../docs/testcase-psram.md)。

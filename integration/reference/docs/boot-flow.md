# 启动流程

[English](boot-flow.en.md)

Verilator 通过 `+bootrom=<path>` 读取原始二进制。boot、uart、gpio、psram 均从源码编译，输出到 `build/sw/<board>/<app>/`。NPC 的复位 PC 和 Flash 基址固定为 `0x30000000`。生成 soc_pkg.sv 时会拒绝与当前 RTL 不一致的启动地址及 Flash、PSRAM 窗口。

## 模板流程

1. 复位后进入 SoC 启动地址，取指路径走 SPI flash。
2. 仿真 harness 通过 `+bootrom=<path>` 传入原始 flash 镜像路径。
3. 默认快速路径直接读镜像。设置 `FAST_FLASH=0` 后经过 SPI 控制器与器件模型。
4. `sw/ecos/start.S` 中的启动代码初始化栈、清零 `.bss`，然后调用 `main`。
5. 平台驱动使用 `sw/ecos/` 下的 board-package 头文件。

Verilator 仿真应使用 `.bin` 镜像。传入 ELF 文件时，仿真会把 ELF 容器字节当作 flash 内容加载。

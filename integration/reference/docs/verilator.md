# Verilator

[English](verilator.en.md)

唯一仿真顶层为仓库根目录的 `FrameTop`。参考设计 filelist 为
`hw/filelist/frame.f`，仿真 harness 为 `dv/verilator/csrc/sim_main.cpp`。

```sh
make reference-verilate
make reference-sim
make reference-test
make reference-test REFERENCE_TEST=uart
make reference-test REFERENCE_TEST=psram FAST_PSRAM=0 FAST_FLASH=0
```

从主仓库根目录运行。需要支持 RV32IM 的 `riscv64-unknown-elf-` 工具链或自定义 `CROSS_COMPILE`。通过 `ASSEMBLY_OUTPUT` 指定组装目录时，模拟器使用该目录中的 simulation.f 和 assembly.lock.json，要求 `reference=true`。四项回归从源码构建，周期上限均为 300 万。默认 `reference-sim` 运行 hello 并等待 `done!`。自定义镜像使用 `REFERENCE_IMAGE` 和对应的 `UART_STOP_TEXT` 或 `GPIO_EXPECT`。设置多项条件时须全部满足，提前结束、超时、UART 失败标记或帧错误都会失败。

启动用例还会检查缺少判据、仅运行一个周期、在复位期匹配 GPIO 零值、掩码未选中有效 GPIO 的运行都被拒绝。

板级默认时钟为 50 MHz，UART 目标 115200、8N1。固件分频取最近整数 27，实际位宽为 432 个时钟。测试台以目标波特率独立计算采样周期，在 user_io[7] 注入 RX，从 user_io[8] 采样 TX。验收使用串行解码结果。日志中的仿真 tick 是半个时钟周期，不能当作板级纳秒数。

`FAST_FLASH=1`、`FAST_PSRAM=1` 默认开启，分别设为 0 可验证 SPI 和 QSPI 串行路径。Verilator 使用逻辑引脚和内部器件模型。工艺引脚验证另见[逻辑交付](../../docs/cn/tapeout.md)。

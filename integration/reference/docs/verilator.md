# Verilator

[English](verilator.en.md)

仿真使用 `dv/verilator/FrameReferenceSim.sv` 包装真实的 `FrameTop`，观测槽位 0 的门控时钟、复位和引脚驱动状态。综合与物理交付仍以 `FrameTop` 为顶层。参考设计文件列表为 `hw/filelist/frame.f`，C++ 仿真驱动为 `dv/verilator/csrc/sim_main.cpp`。

```sh
make reference-verilate
make reference-sim
make reference-test
make reference-test REFERENCE_TEST=uart
make reference-test REFERENCE_TEST=psram FAST_PSRAM=0 FAST_FLASH=0
```

`make reference-verilate`、`make reference-sim` 和 `make reference-test` 先执行 `make integrate`。当前组装通过 lint 和随包测试后，模拟器才会启动。组装失败会保留上次通过的目录和验收记录。

从主仓库根目录运行。需要支持 RV32IM 的 `riscv64-unknown-elf-` 工具链或自定义 `CROSS_COMPILE`。通过 `ASSEMBLY_OUTPUT` 指定组装目录时，模拟器使用该目录中的 simulation.f 和 assembly.lock.json，要求 `reference=true`。四项回归从源码构建，周期上限均为 300 万。默认 `reference-sim` 运行 hello 并等待 `done!`。自定义镜像使用 `REFERENCE_IMAGE` 和对应的 `UART_STOP_TEXT` 或 `GPIO_EXPECT`。设置多项条件时须全部满足，提前结束、超时、UART 失败标记或帧错误都会失败。

`FrameReferenceSim` 分开处理板端数据、驱动使能和引脚读回。板端通过独立引脚选中槽 0 和时钟模式，管理核保持屏蔽。每次求值均检查驱动冲突和外部电平读回。默认参考组装不含用户宏。

GPIO[53:0] 对应 user_io[72:19]，GPIO[60:54] 对应 user_io[6:0]。所有 GPIO 与选槽和 PLL 配置独立。GPIO 固件检查 GPIO1[28:22] 的输入与输出。

`GPIO_EXPECT` 按序匹配，每个槽位 0 时钟上升沿之后最多匹配一项。只有槽位 0 退出复位且掩码内全部位由设计驱动时才采样。`GPIO_EXPECT_MASK` 默认 `0xf`，应只包含期望读回的输出位。空掩码、超出 GPIO[60:0] 的位、与 `GPIO_DRIVE` 重叠的位均会报错。启动回归还使用不写 GPIO 的自跳转固件检查单零和连续零，防止把复位和高阻状态误判为输出。

板级默认时钟为 50 MHz，UART 目标 115200、8N1。固件分频取最近整数 27，实际位宽为 432 个时钟。测试台以目标波特率独立计算采样周期，在 user_io[7] 注入 RX，从 user_io[8] 采样 TX。验收使用串行解码结果。`REFERENCE_PLL=1` 使测试台在复位期间驱动[共享 PLL 配置](../../docs/cn/pll.md) `0x1103`，配置引脚保持专用。此时，固件分频为 54，位宽为 864 个 100 MHz 周期。仿真 tick 为 1 ps，超时和 RX 起点以板钟周期计数。驱动器逐个处理板钟边沿间的定时事件，在求值期间保持板端驱动稳定，并检查槽位周期。

`FAST_FLASH=1`、`FAST_PSRAM=1` 默认开启，分别设为 0 可验证 SPI 和 QSPI 串行路径。Verilator 使用逻辑引脚和内部器件模型。工艺引脚验证另见[逻辑交付](../../docs/cn/tapeout.md)。

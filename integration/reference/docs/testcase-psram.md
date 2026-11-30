# PSRAM 访问测试

[English](testcase-psram.en.md)

参考设计连接一颗 8 MiB QSPI PSRAM，地址为 `0xc0000000..0xc07fffff`。`config/memory.yml` 和 `sw/ecos/board.h` 定义相同的基地址和大小。

从主仓库运行：

```sh
make reference-test REFERENCE_TEST=psram
```

`integration/reference/tests.json` 指定 APP=psram、sys_uart 驱动和 xip 链接模式。测试从[main.c](../sw/ecos/templates/psram/main.c)构建镜像到 `integration/reference/build/sw/mpc-soc/psram/psram.bin`，然后启动 FrameTop 仿真。FRAME_SIM_MODELS 将外部引脚连接到一颗 ESP_PSRAM64H 模型；流片 RTL 中使用真实 PSRAM 引脚。

| 地址 | 宽度 | 写入并读回的数据 |
| --- | --- | --- |
| 0xc0000000 | word | 0x11223344 |
| 0xc0000004 | word | 0x55667788 |
| 0xc0010000 | word | 0x01010101 |
| 0xc0400100 | word | 0x0c040100 |
| 0xc07ffffc | word | 0xa5a5a5a5 |
| 0xc0000201 | byte | 0x5a |
| 0xc0000302 | halfword | 0x1357 |

程序打印 `psram basic test start`，完成读回比较后打印 `psram ok`。回归在观察到 psram ok 时通过；出现 psram fail、进程异常或在 1000000 个仿真时钟周期 内未完成则失败。失败信息包含访问宽度、地址、期望值和实际值。

此测试检查参考设计的功能读写，不验证带宽、物理时序、刷新行为或多核一致性。

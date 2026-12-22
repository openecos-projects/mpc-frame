# PSRAM 访问测试

[English](testcase-psram.en.md)

参考设计连接一颗 8 MiB QSPI PSRAM，地址为 `0xc0000000..0xc07fffff`。`config/memory.yml` 和 `sw/ecos/board.h` 定义相同的基地址和大小。

从主仓库运行：

```sh
make reference-test REFERENCE_TEST=psram
make reference-test REFERENCE_TEST=psram FAST_PSRAM=0 FAST_FLASH=0
```

`integration/reference/tests.json` 指定 APP=psram、sys_uart 驱动和 xip 链接模式。测试从[main.c](../sw/ecos/templates/psram/main.c)构建镜像到 `integration/reference/build/sw/mpc-soc/psram/psram.bin`，然后启动 FrameTop 仿真。默认走按字对齐的快速模型。第二条命令使用串行控制器和 ESP_PSRAM64H 器件模型。

| 地址 | 宽度 | 写入并读回的数据 |
| --- | --- | --- |
| 0xc0000000 | word | 0x11223344 |
| 0xc0000004 | word | 0x55667788 |
| 0xc0010000 | word | 0x01010101 |
| 0xc0400100 | word | 0x0c040100 |
| 0xc07ffffc | word | 0xa5a5a5a5 |
| 0xc0000201 | byte | 0x5a |
| 0xc0000302 | halfword | 0x1357 |

混合宽度用例在 0xc0000200 写入 0x11223344 后验证窄读，再依次写偏移 1 的字节和偏移 2 的半字。整字应依次变为 0x11225a44 和 0x13575a44，相邻字应保持 0x89abcdef。

程序打印 `psram basic test start`，完成读回比较后打印 `psram ok`。回归在观察到 psram ok 时通过；出现 psram fail、进程异常或在 300 万个仿真时钟周期内未完成则失败。失败信息包含访问宽度、地址、期望值和实际值。

此测试检查参考设计的功能读写，不验证带宽、物理时序、刷新行为或多核一致性。

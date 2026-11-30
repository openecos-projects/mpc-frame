# 固定启动测试输入

[English](README.en.md)

当前只保留两个无需重新编译的验收镜像：

- `hello/retrosoc_fw.bin`：Flash XIP 与 UART 输出。
- `uart_poll/uart_poll.bin`：UART 输入与输出。

GPIO 和 PSRAM 镜像由 `make reference-test` 从 `sw/ecos/templates/` 重新构建。

测试配置统一位于 `integration/reference/tests.json`。这两个镜像是版本管理的输入；新编译产物放入 build/。

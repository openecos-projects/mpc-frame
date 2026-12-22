# 存档启动镜像

[English](README.en.md)

保留 `hello/retrosoc_fw.bin` 和 `uart_poll/uart_poll.bin` 供已有实验使用。它们未按当前板级 UART 配置重新编译。日常验收使用 `make reference-test` 从[参考固件](../README.md)构建四项测试。请把新生成的镜像放在 integration/reference/build/ 下。

# PSRAM access test

[中文说明](testcase-psram.md)

The reference connects one 8 MiB QSPI PSRAM at `0xc0000000..0xc07fffff`. `config/memory.yml` and `sw/ecos/board.h` define the same base and size.

Run from the main repository:

```sh
make reference-test REFERENCE_TEST=psram
```

`integration/reference/tests.json` selects APP=psram, the sys_uart driver, and xip linking. It builds [main.c](../sw/ecos/templates/psram/main.c) into `integration/reference/build/sw/mpc-soc/psram/psram.bin`, then runs FrameTop. FRAME_SIM_MODELS connects the external pins to one ESP_PSRAM64H model; tapeout RTL uses physical PSRAM pins.

| Address | Width | Written and read back |
| --- | --- | --- |
| 0xc0000000 | word | 0x11223344 |
| 0xc0000004 | word | 0x55667788 |
| 0xc0010000 | word | 0x01010101 |
| 0xc0400100 | word | 0x0c040100 |
| 0xc07ffffc | word | 0xa5a5a5a5 |
| 0xc0000201 | byte | 0x5a |
| 0xc0000302 | halfword | 0x1357 |

Firmware prints `psram basic test start`, then `psram ok` after readback comparisons. The runner passes on psram ok; psram fail, a process error, or failure to complete within 1000000 simulated clock cycles fails the run. Firmware diagnostics include access width, address, expected value, and actual value.

This is a functional access test, without bandwidth, physical timing, refresh, or multicore coherence checks.

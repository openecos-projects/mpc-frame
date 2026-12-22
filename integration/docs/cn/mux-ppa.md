# IO 复用器 PPA

[English](../en/mux-ppa.md)

独立测量 `DesignIoMux` 的 66 位输出及 66 位输出使能。顶层将常量 `DESIGN_PRESENT` 传给复用器。最多四个已占用槽位时采用独热预译码，更多槽位使用逐路比较。切换路径不增加寄存器或时钟周期。阈值是对下列样例的工程选择，其他占用组合需要单独评估。

## 输入与运行

准备 [ICsprout55 主线版本](https://github.com/openecos-projects/icsprout55-pdk/tree/525ac37736bc43223259d853e20314f5bf60fe33)，在该目录安装 9TSVT BASIC NLDM 发布文件，并将 `ICS55_PDK_ROOT` 指向根目录。脚本检查 `sha256/release-files.sha256` 及五个 Liberty 文件的摘要。需要 Python 3.11 以上、带 slang 和 ABC 的 Yosys 及 OpenSTA。可用 `YOSYS` 和 `OPENSTA` 指定可执行文件。验证用工具为 Yosys 0.60 和 OpenSTA 2.6.0。

```sh
# ICS55_PDK_ROOT, YOSYS and OPENSTA are environment variables
make mux-ppa
```

脚本在 `build/mux-ppa/current/` 下保存各组的测试顶层、综合脚本、映射网表、时序和功耗日志。`summary.json` 记录工具版本、源码和库摘要以及各角结果。使用 `python3 integration/scripts/mux_ppa.py --label trial --rtl path/to/DesignIoMux.sv` 比较另一实现。缺少 DESIGN_PRESENT 参数的输入可附加 `--legacy`。同名运行会更新本地结果。

| 样例 | 独立输入槽位 |
| --- | --- |
| single | 0 |
| sparse | 0、1、63、127 |
| full | 0 至 127 |

## 测量范围

空槽数据和使能固定为零。各样例只在 TT 1.2 V 25 °C 映射一次，随后在 TT、SS 1.08 V 和 FF 1.32 V 的五个角分析同一网表。SS、FF 各检查 −40 °C 与 125 °C。虚拟周期 10 ns，输入延迟 2 ns，输出延迟 1 ns，驱动 BUFX4_9TSVT，负载 10 fF。

`slack_ns` 包含选择、数据和使能路径，`payload_slack_ns` 只看数据与输出使能。负裕量或最大转换时间、电容违规会使命令失败。面积单位 µm²。功耗以 W 计，采用输入活动率 0.1、占空比 0.5 的无向量估计。测量未覆盖实际切换、互连 RC、时钟树、保持时间、IO pad 或完整 SoC。集成变更应复跑 `make regression technology-test`，整芯片时序由后端独立验证。

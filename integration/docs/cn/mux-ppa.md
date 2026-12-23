# IO 复用器的 ECC 评估

[English](../en/mux-ppa.md)

`DesignIoMux` 从 128 个槽位选择 73 位数据和 73 位输出使能。FrameTop 传入常量 `DESIGN_PRESENT` 掩码。占用不超过四个槽位时使用独热预译码，其余配置按槽比较。路径保持组合逻辑。

按 [ECC 后端说明](ecc.md) 配置环境。每个样例、每个角各建一个 ECC `syn_sta` 工程。所有工程均以 `ecc check`、`ecc run` 和 `ecc status` 执行，选择同一组工艺条件下的 9T SVT、LVT、HVT 库独立映射和时序分析。跨角比较时要考虑网表可能不同。

```sh
make mux-ppa MUX_LABEL=trial01
```

默认标签为 `reference`。另一个实现可用 `python3 integration/scripts/mux_ppa.py --label trial02 --rtl path/to/DesignIoMux.sv` 测试。无掩码参数的模块加 `--legacy`。每次指定新标签，保留已有结果。

| 样例 | 独立数据和 OE 输入 |
| --- | --- |
| single | 0 |
| sparse | 0、1、63、127 |
| full | 全部 128 个槽位 |

空槽输入固定为零。五个角为 SS 1.08 V 的 125 °C 和 −40 °C、TT 1.20 V 的 25 °C、FF 1.32 V 的 −40 °C 和 125 °C。[约束](../../backend/mux.toml) 用单独的预算时钟端口规定 10 ns 单周期，最大输入和输出延迟分别为 2 ns 和 1 ns，最小均为 0，输出负载为 10 fF。显式设置建立 1 周期、保持 0 周期。ECC 的时钟不确定度也参与检查。组合接口的最短路径可能违反这一保持预算。

每轮启动时读取一次 RTL 和时序约束，每个样例只生成一次包装模块。15 个工程使用这一轮固定的输入，运行中修改源文件只影响新启动的轮次。

查看 `build/ecc/mux/<标签>/summary.json` 和各样例各角的 `impl/`。报告记录映射面积（µm²）、单元数、网表摘要、建立和保持裕量（ns）、电容、扇出及转换时间违规数。缺失 STA、单周期约束无效、负裕量或电气违规会导致命令失败。命令按角保留已经得到的数据，完整结果应有 15 项。此评估没有布线 RC、焊盘或实际开关活动。ECC 的综合后 STA 不提供功耗，芯片功耗单独查看 ECC 后端 power_analysis。

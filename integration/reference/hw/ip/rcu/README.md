# RCU 时钟复位控制

[English](README.en.md)

[apb4_rcu.sv](rtl/apb4_rcu.sv) 提供 APB 寄存器、分频和时钟选择逻辑，寄存器地址定义在 [rcu_define.svh](rtl/rcu_define.svh)。

[rcu_core.sv](rtl/rcu_core.sv) 使用参考时钟直通，pll_lock_o 固定为 0，没有例化模拟 PLL。参考 SoC 将 pll_en_i 和 clk_cfg_i 设为 0；不能将此实现视为已接入 PLL 的工艺版本。

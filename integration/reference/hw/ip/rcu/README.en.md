# RCU clock and reset control

[中文说明](README.md)

[apb4_rcu.sv](rtl/apb4_rcu.sv) implements APB registers, division, and clock selection. Register addresses are defined in [rcu_define.svh](rtl/rcu_define.svh).

[rcu_core.sv](rtl/rcu_core.sv) passes through the reference clock and ties pll_lock_o low; it does not instantiate an analog PLL. The reference SoC ties pll_en_i and clk_cfg_i low. This implementation does not provide a process PLL binding.

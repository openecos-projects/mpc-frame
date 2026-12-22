# The divider and the PLL are both referenced to the ungated 50 MHz pad.
create_generated_clock -name pll_ref -source [get_ports clock] -divide_by 2 [get_pins u_pll/REFCLK]
create_generated_clock -name pll_out -source [get_ports clock] -multiply_by 2 [get_pins u_pll/CKOUT1]

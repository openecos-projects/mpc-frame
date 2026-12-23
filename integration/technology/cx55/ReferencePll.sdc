# REFCLK derives from the board. Model CKOUT1 independently since the
# abstract macro has no phase/lock guarantee. Analyze each strap mode.
create_generated_clock -name pll_ref -source [get_ports clock] -divide_by 2 [get_pins u_pll/REFCLK]
create_clock -name pll_out -period $FRAME_PLL_PERIOD_NS [get_pins u_pll/CKOUT1]

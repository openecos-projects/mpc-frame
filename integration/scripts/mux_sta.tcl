read_liberty $::env(LIB)
read_verilog mapped.v
link_design MuxBench
create_clock -name vclk -period 10.0
set_input_delay -clock vclk 2 [all_inputs]
set_output_delay -clock vclk 1 [all_outputs]
set_driving_cell -lib_cell BUFX4_9TSVT [all_inputs]
# ABC uses the same input driver and a 10 fF output load.
set_load 0.01 [all_outputs]
set_power_activity -input -activity 0.1 -duty 0.5
report_checks -path_delay max -digits 5
puts PAYLOAD
report_checks -from [get_ports {data_i* oe_i*}] -path_delay max -digits 5
puts ELECTRICAL
report_check_types -max_slew -max_capacitance -violators
report_power -digits 5
exit

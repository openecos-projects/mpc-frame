# Logical timing template, sourced after read/link. Units are ns and pF.
# Override these values before sourcing to match the board and backend budget.
if {![info exists FRAME_CLOCK_PERIOD_NS]} { set FRAME_CLOCK_PERIOD_NS 10.0 }
if {![info exists FRAME_INPUT_MAX_NS]} { set FRAME_INPUT_MAX_NS 2.0 }
if {![info exists FRAME_OUTPUT_MAX_NS]} { set FRAME_OUTPUT_MAX_NS 1.0 }
if {![info exists FRAME_IO_MIN_NS]} { set FRAME_IO_MIN_NS -0.1 }
if {![info exists FRAME_INPUT_TRANSITION_NS]} { set FRAME_INPUT_TRANSITION_NS 0.2 }
if {![info exists FRAME_OUTPUT_LOAD_PF]} { set FRAME_OUTPUT_LOAD_PF 0.2 }

# The clock propagates through POSCX and the library-recognized ICG cells.
# No references to synthesis-generated gate names or artificial gated periods.
create_clock -name frame_clock -period $FRAME_CLOCK_PERIOD_NS [get_ports clock]
set frame_inputs [get_ports {user_io[*]}]
set frame_output_names {}
for {set frame_bit 7} {$frame_bit <= 72} {incr frame_bit} {
    lappend frame_output_names [format {user_io[%d]} $frame_bit]
}
set frame_outputs [get_ports $frame_output_names]
set_input_delay -max $FRAME_INPUT_MAX_NS -clock frame_clock $frame_inputs
set_input_delay -min $FRAME_IO_MIN_NS -clock frame_clock $frame_inputs
set_output_delay -max $FRAME_OUTPUT_MAX_NS -clock frame_clock $frame_outputs
set_output_delay -min $FRAME_IO_MIN_NS -clock frame_clock $frame_outputs
set_input_transition $FRAME_INPUT_TRANSITION_NS [get_ports {clock reset user_io[*]}]
set_load $FRAME_OUTPUT_LOAD_PF $frame_outputs
# Reset and selector exceptions are intentionally not inferred. Review them
# with the CDC/reset protocol; do not cut payload input-to-output timing paths.
# These delays describe the external synchronous reset. Internal macro reset
# release is launched by rising-edge control registers and must be timed through
# their decode against the actual ICG clock; do not assume -clock_fall.
set_input_delay -max $FRAME_INPUT_MAX_NS -clock frame_clock [get_ports reset]
set_input_delay -min $FRAME_IO_MIN_NS -clock frame_clock [get_ports reset]

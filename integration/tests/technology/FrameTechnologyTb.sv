module FrameTechnologyTb;
  timeunit 1ns; timeprecision 1ps;
  logic clock = 0;
  logic reset = 1;
  logic [6:0] select = 1;
  logic data = 1;
  logic scan_enable = 0;
  logic scan_data = 0;
  logic force_conflict = 0;
  logic gate_enable = 0;
  logic gate_test_done = 0;
  wire gated_clock;
  tri [72:0] user_io;
  assign user_io[6:0] = select;
  assign user_io[15] = data;
  assign user_io[16] = 1'b0;
  assign user_io[17] = scan_enable;
  assign user_io[18] = scan_data;
  assign user_io[7] = force_conflict ? 1'b0 : 1'bz;
  FrameTop dut(.*);
  FrameClockGate gate_probe(.clock(clock), .enable(gate_enable), .gated_clock(gated_clock));
  always #5 clock = ~clock;

  initial begin
    #6; gate_enable = 1;
    #1; if (gated_clock !== 0) $fatal(1, "ICG enabled in the middle of a high pulse");
    #9; if (gated_clock !== 1) $fatal(1, "ICG did not enable at the next rising edge");
    gate_enable = 0;
    #1; if (gated_clock !== 1) $fatal(1, "ICG truncated a high pulse");
    #9; if (gated_clock !== 0) $fatal(1, "ICG did not disable");
    gate_test_done = 1;
  end

  task automatic select_slot(input logic [6:0] slot);
    @(negedge clock); reset = 1; select = slot;
    repeat (20) @(negedge clock);
    if (user_io[10:7] !== 4'bzzzz) $fatal(1, "pads must release during reset");
    reset = 0;
    repeat (8) @(negedge clock);
  endtask

  initial begin
    select_slot(1);
    if (user_io[10:7] !== 4'b1111) $fatal(1, "9T flop, inverters and scan flop in data mode");
    if (dut.payload_in[3:0] !== 4'b1111) $fatal(1, "driven pad readback disabled");
    if (dut.user_io_in[6:0] !== 1) $fatal(1, "selector input pads");
    if (dut.design_clock[127] !== 0) $fatal(1, "unselected ICG is running");
    force_conflict = 1;
    #1; if (user_io[7] !== 1'bx) $fatal(1, "opposing pad drivers must resolve to X");
    force_conflict = 0;
    #1; if (user_io[7] !== 1'b1) $fatal(1, "pad did not recover from contention");
    scan_enable = 1;
    repeat (2) @(negedge clock);
    if (user_io[10:7] !== 4'b0111) $fatal(1, "scan cell did not select SI");
    data = 0;
    scan_data = 1;
    repeat (2) @(negedge clock);
    if (user_io[10:7] !== 4'b1110) $fatal(1, "sequential cells did not capture inputs");
    scan_enable = 0;
    select_slot(127);
    if (user_io[10:7] !== 4'b0110 || dut.design_clock[1] !== 0)
      $fatal(1, "slot switch / clock isolation");
    select_slot(64);
    if (user_io[10:7] !== 4'bzzzz || dut.payload_oe !== 0)
      $fatal(1, "empty slot must release pads");
    if (!gate_test_done) $fatal(1, "clock gate probe did not finish");
    $display("ICS55 v2 PAD / ICG / STANDARD CELL / NETLIST ASSEMBLY PASS");
    $finish;
  end
  initial begin #10000; $fatal(1, "timeout"); end
endmodule

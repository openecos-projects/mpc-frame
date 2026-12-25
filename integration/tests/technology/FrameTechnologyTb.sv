module FrameTechnologyTb;
  timeunit 1ns; timeprecision 1ps;
  logic clock = 0;
  logic reset = 1;
  logic [4:0] select = 1;
  logic data = 1;
  logic force_conflict = 0;
  logic gate_enable = 0;
  logic gate_test_done = 0;
  wire gated_clock;
  tri [93:0] user_io;
  assign user_io[15] = data;
  assign user_io[16] = 1'b0;
  assign user_io[7] = force_conflict ? 1'b0 : 1'bz;
  logic [12:0] straps = 13'd0;
  wire mgmt_tx;
  FrameTop dut (.clock(clock), .reset(reset), .user_io(user_io),
    .slot_sel(select), .pll_en(straps[12]), .pll_bp(straps[11]), .pll_n(straps[10:3]),
    .pll_select(straps[2]), .pll_od(straps[1:0]), .mgmt_en(1'b0), .mgmt_rx(1'b1), .mgmt_tx(mgmt_tx));
  FrameClockGate gate_probe(.clock(clock), .enable(gate_enable), .gated_clock(gated_clock));
  always #10 clock = ~clock;

  initial begin
    #11; gate_enable = 1;
    #1; if (gated_clock !== 0) $fatal(1, "ICG enabled in the middle of a high pulse");
    #19; if (gated_clock !== 1) $fatal(1, "ICG did not enable at the next rising edge");
    gate_enable = 0;
    #1; if (gated_clock !== 1) $fatal(1, "ICG truncated a high pulse");
    #19; if (gated_clock !== 0) $fatal(1, "ICG did not disable");
    gate_test_done = 1;
  end

  task automatic select_slot(input logic [4:0] slot);
    @(negedge clock); reset = 1; select = slot;
    @(negedge clock);
    if (user_io[6:0] !== 7'bz || dut.payload_oe !== 0)
      $fatal(1, "user pads not released before reconfiguration");
    repeat (19) @(negedge clock);
    if (user_io[9:7] !== 3'bzzz) $fatal(1, "pads must release during reset");
    reset = 0;
    repeat (8) @(negedge clock);
  endtask

  initial begin
    if ($bits(dut.user_io) != 94 || $bits(dut.slot_sel) != 5 ||
        $bits({dut.clock, dut.reset, dut.slot_sel, dut.pll_en, dut.pll_bp, dut.pll_n,
               dut.pll_select, dut.pll_od, dut.mgmt_en, dut.mgmt_rx, dut.mgmt_tx, dut.user_io}) != 117)
      $fatal(1, "FrameTop pin count mismatch");
    // Check each physical input path while reset keeps the slot clocks off.
    for (int i = 0; i < 18; i++) begin
      @(negedge clock);
      {straps, select} = 18'b1 << i;
      #1;
      if (dut.pin_profile !== (18'b1 << i))
        $fatal(1, "configuration pad %0d did not reach the controller", i);
    end
    straps = 0;
    select_slot(1);
    if (user_io[9:7] !== 3'b111) $fatal(1, "9TSVT flip-flop / 9TLVT and 9THVT inverters");
    if (dut.payload_in[2:0] !== 3'b111) $fatal(1, "driven pad readback disabled");
    if (dut.design_id !== 1 || user_io[93] !== 1 || dut.payload_in[93] !== 1)
      $fatal(1, "pad 93 did not reflect macro output 93");
    if (dut.design_clock[31] !== 0) $fatal(1, "unselected ICG is running");
    force_conflict = 1;
    #1; if (user_io[7] !== 1'bx) $fatal(1, "opposing pad drivers must resolve to X");
    force_conflict = 0;
    #1; if (user_io[7] !== 1'b1) $fatal(1, "pad did not recover from contention");
    data = 0;
    repeat (2) @(negedge clock);
    if ({user_io[9:7], user_io[93]} !== 4'b1100 || dut.design_id !== 1) $fatal(1, "sequential cell did not capture input");
    select_slot(31);
    if ({user_io[9:7], user_io[93]} !== 4'b1100 || dut.design_id !== 31 || dut.design_clock[1] !== 0)
      $fatal(1, "slot switch / clock isolation");
    select_slot(16);
    if (user_io[93] !== 1'bz || user_io[9:0] !== 10'bz || dut.payload_oe !== 0)
      $fatal(1, "empty slot must release pads");
    if (!gate_test_done) $fatal(1, "clock gate probe did not finish");
    $display("CX55 PAD / ICG / STANDARD CELL / NETLIST ASSEMBLY PASS");
    $finish;
  end
  initial begin #10000; $fatal(1, "timeout"); end
endmodule

// Real CDG, 9T and PLL models plus the reference SoC and a user RTL fixture.
module FramePllPadsTb;
  timeunit 1ns; timeprecision 1ps;
  logic clock = 0, reset = 1;
  logic [4:0] id = 7;
  logic user_drive = 0, ref_drive = 0;
  tri [93:0] user_io;
  assign user_io[16:15] = user_drive ? 2'b01 : 2'bzz;
  assign user_io[7] = ref_drive ? 1'b1 : 1'bz;
  assign user_io[12] = ref_drive ? 1'b0 : 1'bz;
  wire [12:0] straps = id == 0 ? 13'h1103 : 13'd0;
  wire mgmt_tx;
  FrameTop dut (.clock(clock), .reset(reset), .user_io(user_io),
    .slot_sel(id), .pll_en(straps[12]), .pll_bp(straps[11]), .pll_n(straps[10:3]),
    .pll_select(straps[2]), .pll_od(straps[1:0]), .mgmt_en(1'b0), .mgmt_rx(1'b1), .mgmt_tx(mgmt_tx));
  always #10 clock = !clock;

  integer ref_edges = 0, user_edges = 0;
  time ref_prev, user_prev, start;
  always @(posedge dut.design_clock[0]) begin
    if (!ref_drive || $time-start < 20480) $fatal(1, "unexpected reference edge");
    if (ref_edges && $time-ref_prev != 10) $fatal(1, "reference period");
    if (ref_edges < 2 && !dut.design_reset[0]) $fatal(1, "early release");
    ref_prev = $time;
    ref_edges++;
  end
  always @(posedge dut.design_clock[7]) begin
    if (!user_drive) $fatal(1, "unexpected user edge");
    if (user_edges && $time-user_prev != 20) $fatal(1, "user period");
    user_prev = $time;
    user_edges++;
  end

  task automatic select_slot(input logic [4:0] slot);
    @(negedge clock);
    user_drive = 0;
    ref_drive = 0;
    reset = 1;
    #2 id = slot;
    @(negedge clock);
    if (user_io[6:0] !== 7'bz || user_io[93:60] !== 34'bz || dut.payload_oe !== 0)
      $fatal(1, "user pads still driven on reset");
    repeat (19) @(negedge clock);
    if (dut.payload_oe !== 0 || user_io[59:7] !== {53{1'bz}}) $fatal(1, "reset isolation");
    user_edges = 0;
    ref_edges = 0;
    user_drive = slot == 7;
    ref_drive = slot == 0;
    start = $time;
    reset = 0;
  endtask

  task automatic check_user;
    select_slot(7);
    repeat (10) @(negedge clock);
    repeat (12) @(negedge clock);
    if (user_edges != 22 || dut.design_id !== 7 || {user_io[9:7], user_io[93]} !== 4'b1111 || dut.pll_enable)
      $fatal(1, "slot 7 output, clock count or EN");
  endtask

  logic [31:0] command;
  initial begin
    check_user();
    select_slot(31);
    repeat (1100) @(negedge clock);
    if (user_io !== 94'bz || dut.pll_enable) $fatal(1,"empty slot");
    select_slot(0);
    repeat (150) @(negedge clock);
    if (dut.selection_valid || user_io[11:8] !== 4'bzzzz) $fatal(1,"acquisition isolation");
    check_user(); // interrupt acquisition
    select_slot(0);
    repeat (1024) begin
      @(negedge clock);
      if (dut.selection_valid || dut.payload_oe !== 0) $fatal(1, "early pin drive");
    end
    wait (user_io[10] === 1'b1);
    @(negedge user_io[10]);
    repeat (32) begin
      @(posedge user_io[9]);
      if (user_io[10] !== 1'b0) $fatal(1,"early flash CS");
      command = {command[30:0], user_io[11]};
    end
    if (dut.u_reference.u_reference_soc.soc.DefDevice_4.m.apb4_presetn !== 1'b1 ||
        dut.u_reference.u_reference_soc.soc.DefDevice_4.m.s_bit_cdiv !== 2'b00 ||
        dut.u_reference.u_reference_soc.soc.DefDevice_4.m.s_core_div_val !== 8'd3)
      $fatal(1, "RCU divider did not leave reset with the default selection");
    if (ref_edges < 32 || command !== 32'h03000000 || user_io[8] !== 1)
      $fatal(1, "bad XIP command or UART idle");
    check_user();
    $display("FRAME PLL PADS PASS 7 -> 31 -> 0 (abort) -> 7 -> 0 (XIP) -> 7");
    $finish;
  end
  initial begin #150000; $fatal(1, "PLL pads timeout"); end
endmodule

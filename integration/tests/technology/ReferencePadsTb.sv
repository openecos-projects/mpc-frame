// Check the first XIP transaction using only package pins and the system clock.
module ReferencePadsTb;
  timeunit 1ns; timeprecision 1ps;
  logic clock = 0;
  logic reset = 1;
  tri [93:0] user_io;
  assign user_io[7] = 1'b1;
  assign user_io[12] = 1'b0;
  wire [12:0] straps = 13'd0;
  wire mgmt_tx;
  FrameTop dut (.clock(clock), .reset(reset), .user_io(user_io),
    .slot_sel(5'd0), .pll_en(straps[12]), .pll_bp(straps[11]), .pll_n(straps[10:3]),
    .pll_select(straps[2]), .pll_od(straps[1:0]), .mgmt_en(1'b0), .mgmt_rx(1'b1), .mgmt_tx(mgmt_tx));
  always #10 clock = ~clock;
  logic [31:0] command;
  initial begin
    repeat (20) @(negedge clock);
    if (user_io[93:73] !== 21'bz || user_io[11:8] !== 4'bzzzz) $fatal(1, "reset isolation");
    reset = 0;
    wait (user_io[10] === 1'b1);
    @(negedge user_io[10]);
    repeat (32) begin
      @(posedge user_io[9]);
      if (user_io[10] !== 1'b0) $fatal(1, "early release of flash CS");
      command = {command[30:0], user_io[11]};
    end
    if (user_io[93:73] !== 21'bz) $fatal(1, "slot 0 drove an unassigned pad");
    if (command !== 32'h03000000) $fatal(1, "bad first SPI command %h", command);
    if (user_io[8] !== 1'b1) $fatal(1, "UART does not idle high");
    $display("REFERENCE PAD XIP COMMAND PASS");
    $finish;
  end
  initial begin #100000; $fatal(1, "no external flash transaction"); end
endmodule

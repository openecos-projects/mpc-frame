// Check the first XIP transaction using only package pins and the system clock.
module ReferencePadsTb;
  timeunit 1ns; timeprecision 1ps;
  logic clock = 0;
  logic reset = 1;
  tri [72:0] user_io;
  assign user_io[6:0] = reset ? 7'd0 : 7'bz;
  assign user_io[7] = 1'b1;
  assign user_io[12] = 1'b0;
  assign user_io[72:60] = reset ? 13'd0 : 13'bz;
  FrameTop dut(.*);
  always #10 clock = ~clock;
  logic [31:0] command;
  initial begin
    repeat (20) @(negedge clock);
    if (user_io[11:8] !== 4'bzzzz) $fatal(1, "reset isolation");
    reset = 0;
    wait (user_io[10] === 1'b1);
    @(negedge user_io[10]);
    repeat (32) begin
      @(posedge user_io[9]);
      if (user_io[10] !== 1'b0) $fatal(1, "early release of flash CS");
      command = {command[30:0], user_io[11]};
    end
    if (command !== 32'h03000000) $fatal(1, "bad first SPI command %h", command);
    if (user_io[8] !== 1'b1) $fatal(1, "UART does not idle high");
    $display("REFERENCE PAD XIP COMMAND PASS");
    $finish;
  end
  initial begin #100000; $fatal(1, "no external flash transaction"); end
endmodule

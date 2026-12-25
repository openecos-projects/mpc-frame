// Exchange full UART frames with the host via stdin/stdout.
module HostTb;
  timeunit 1ns; timeprecision 1ps;
  localparam int TICKS = 16;
  logic clock = 0, reset = 1;
  always #10 clock = !clock;
  tri [72:0] user_io;
  `include "Host.svh"
  FrameTop dut (.slot_sel(7'd0), .pll_en(1'b0), .pll_bp(1'b0),
    .pll_n(8'd0), .pll_select(1'b0), .pll_od(2'd0), .mgmt_en(1'b1), .*);
  defparam dut.u_manager.uart.BIT_CYCLES = TICKS;
  logic [47:0] packet, answer;
  initial begin
    repeat (24) @(negedge clock);
    reset = 0;
    while ($fscanf(32'h80000000, "%h", packet) == 1) begin
      fork
        send_frame(packet);
        receive_frame(answer);
      join
      $display("UART_REPLY %h", answer);
      $fflush();
    end
    $finish;
  end
  initial begin #10000000; $fatal(1,"host timeout"); end
endmodule

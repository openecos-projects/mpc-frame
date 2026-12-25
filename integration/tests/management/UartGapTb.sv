// Inter-byte idle excludes the entire 8N1 stop bit sent by send_byte.
module GapCheck #(parameter integer TICKS = 434) (output bit done);
  timeunit 1ns; timeprecision 1ps;
  logic clock = 0, reset = 1;
  always #10 clock = !clock;
  `include "Host.svh"
  wire valid;
  wire [31:0] word;
  integer accepted;
  FrameUart #(.BIT_CYCLES(TICKS)) dut (
    .clock(clock), .reset(reset), .rx(mgmt_rx), .tx(mgmt_tx),
    .respond(1'b0), .response(32'b0), .busy(), .valid(valid), .word(word)
  );
  always @(posedge clock) if (valid) begin
    if (word !== 32'h50000000) $fatal(1, "wrong STATUS word");
    accepted++;
  end

  task automatic probe(input integer idle, expected);
    reset = 1;
    repeat (5) @(negedge clock);
    reset = 0;
    accepted = 0;
    repeat (5) @(negedge clock);
    send_byte(8'ha5, 1);
    repeat (idle) @(negedge clock);
    send_byte(8'h50, 1);
    repeat (3) send_byte(0, 1);
    send_byte(checksum(40'ha550000000), 1);
    repeat (5) @(negedge clock);
    if (accepted !== expected)
      $fatal(1, "ticks=%0d idle=%0d accepted=%0d expected=%0d", TICKS, idle, accepted, expected);
  endtask

  initial begin
    probe(0, 1);
    probe(32*TICKS-1, 1);
    probe(32*TICKS, 0);
    probe(32*TICKS+1, 0);
    done = 1;
  end
endmodule

module UartGapTb;
  timeunit 1ns; timeprecision 1ps;
  wire real_rate, accelerated, odd;
  GapCheck #(434) board(real_rate);
  GapCheck #(16) fast(accelerated);
  GapCheck #(17) other(odd);
  initial begin
    wait (real_rate && accelerated && odd);
    $display("UART GAP PASS 32 full idle bits at 434, 16 and 17 clocks/bit");
    $finish;
  end
  initial begin #4000000; $fatal(1, "UART gap timeout"); end
endmodule

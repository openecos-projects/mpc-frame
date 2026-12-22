// Probe APB chip select separately from CPU behavior on unmapped reads.
module ReferenceDecodeTb;
  timeunit 1ns; timeprecision 1ps;
  logic [31:0] addr;
  wire sel;
  APBFanout fanout(.auto_anon_in_psel(1'b1), .auto_anon_in_paddr(addr),
                   .auto_anon_out_2_psel(sel));
  task automatic check(input logic [31:0] address, input logic expected);
    addr = address;
    #1;
    if (sel !== expected) $fatal(1, "unexpected PSRAM selection at %h", addr);
  endtask
  initial begin
    check(32'hbfffffff, 0);
    check(32'hc0000000, 1);
    check(32'hc07fffff, 1);
    check(32'hc0800000, 0);
    check(32'hc1000000, 0);
    check(32'h80000000, 0);
    $display("REFERENCE PSRAM APB DECODE PASS");
    $finish;
  end
endmodule

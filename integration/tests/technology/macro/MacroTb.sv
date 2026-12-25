module MacroTb;
  timeunit 1ns; timeprecision 1ps;
  bit test_passed;
  logic clock, reset;
  logic [108:0] io_in;
  wire [108:0] io_out, io_oe;
  wire [108:0] test_io_oe = 109'h300;
  MacroTop dut (.*);

  initial begin
    clock = 0;
    io_in = 109'h100;
    reset = 1;
    #2 clock = 1;
    #2 clock = 0;
    if (io_oe !== 0 || io_out !== 109'h6) $fatal(1, "reset or inversion");
    #1 reset = 0;
    #2 clock = 1;
    #2 clock = 0;
    if (io_oe !== {1'b1, 108'h7} || io_out !== {1'b1, 108'h7}) $fatal(1, "capture high");
    io_in = 109'h200;
    #1;
    if (io_out !== {1'b1, 108'h1}) $fatal(1, "hold data until active edge");
    #1 clock = 1;
    #1;
    if (io_out !== 0) $fatal(1, "capture low");
    #1 clock = 0;
    io_in = 109'h300;
    #1 clock = 1;
    #1;
    if (io_out !== {1'b1, 108'h1}) $fatal(1, "capture before reset");
    reset = 1;
    #1;
    if (io_out !== 0 || io_oe !== 0) $fatal(1, "async reset");
    test_passed = 1;
    $finish;
  end
endmodule

// Test at the 50 MHz board rate, including reads after a disabled cycle.
module BootRomTb;
  timeunit 1ns; timeprecision 1ps;
  logic clk = 0, ceb = 1;
  logic [7:0] address = 0;
  wire [31:0] q;
  logic [31:0] expected [0:255];
  always #10 clk = !clk;
  ics55_ecos_rom_256x32_m8_b1 dut (
    .A(address), .CEB(ceb), .CLK(clk), .Q(q), .MAR(4'b0), .MARE(1'b0)
  );
  initial begin
    $readmemb("control.romcode", expected);
    for (int i = 0; i < 256; ++i) begin
      @(negedge clk);
      address = i[7:0];
      ceb = 0;
      #5;
      if (i > 0 && q !== expected[i-1]) $fatal(1, "asynchronous read at %0d", i);
      @(posedge clk); #5;
      if (^expected[i] === 1'bx || q !== expected[i])
        $fatal(1, "ROM[%0d] got %h expected %h", i, q, expected[i]);
      @(negedge clk);
      ceb = 1;
      address = ~i[7:0];
      @(posedge clk); #5;
      if (q !== expected[i]) $fatal(1, "CEB hold at %0d", i);
    end
    $display("BOOT ROM PASS 256 words and disabled reads");
    $finish;
  end
endmodule

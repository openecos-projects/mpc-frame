module MacroTop (
  input wire clock, reset,
  input wire [108:0] io_in,
  output wire [108:0] io_out, io_oe
);
  logic data;
  always_ff @(posedge clock or posedge reset)
    if (reset) data <= 1'b0;
    else data <= io_in[8];
  assign io_out = {data, 105'b0, ~io_in[9], ~io_in[9], data};
  assign io_oe = reset ? 109'b0 : {1'b1, 108'h7};
endmodule

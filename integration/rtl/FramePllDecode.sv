// 25 MHz reference. Enumerate the legal {N, SELECT, OD} encodings so
// fractional results cannot be rounded into an enabled output frequency.
// Unused fields do not constrain direct or BP. Unknown required bits fail closed.
module FramePllDecode (
  input wire [12:0] profile,
  output logic direct, bypass, multiply
);
  always_comb begin
    direct = 0;
    bypass = 0;
    multiply = 0;
    case (profile[12])
      1'b0: direct = 1;
      1'b1: case (profile[11])
        1'b1: bypass = 1;
        1'b0: case (profile[10:0])
          {8'd32, 1'b0, 2'd3}: multiply = 1;  // 100 MHz
          {8'd24, 1'b0, 2'd2},
          {8'd48, 1'b0, 2'd3},
          {8'd24, 1'b1, 2'd3}: multiply = 1;  // 150 MHz
          {8'd32, 1'b0, 2'd2}: multiply = 1;  // 200 MHz
          {8'd20, 1'b0, 2'd1},
          {8'd40, 1'b0, 2'd2},
          {8'd20, 1'b1, 2'd2}: multiply = 1;  // 250 MHz
          {8'd24, 1'b0, 2'd1},
          {8'd48, 1'b0, 2'd2},
          {8'd24, 1'b1, 2'd2}: multiply = 1;  // 300 MHz
          {8'd28, 1'b0, 2'd1}: multiply = 1;  // 350 MHz
          {8'd32, 1'b0, 2'd1}: multiply = 1;  // 400 MHz
          default: ;
        endcase
        default: ;
      endcase
      default: ;
    endcase
  end
endmodule

// 25 MHz reference, 500..1200 MHz VCO, N >= 17.
// Unused fields do not constrain direct or BP. Unknown required bits fail closed.
module FramePllDecode (
  input wire [12:0] profile,
  output logic direct, bypass, multiply
);
  wire [7:0] n = profile[10:3];
  always_comb begin
    direct = 0;
    bypass = 0;
    multiply = 0;
    case (profile[12])
      1'b0: direct = 1;
      1'b1: case (profile[11])
        1'b1: bypass = 1;
        1'b0: case (profile[1:0])
          2'd0, 2'd1, 2'd2, 2'd3: begin
            if ((!profile[2] && n >= 20 && n <= 48) ||
                ( profile[2] && n >= 17 && n <= 24)) multiply = 1;
          end
          default: ;
        endcase
        default: ;
      endcase
      default: ;
    endcase
  end
endmodule

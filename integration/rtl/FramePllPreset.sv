// Expand board straps before the existing isolated configuration sampler.
// The manager supplies its own full profile and does not pass through this table.
module FramePllPreset (
  input  wire        enable,
  input  wire [2:0]  cfg,
  output logic [12:0] profile
);
  // {EN, BP, N[7:0], SELECT, OD[1:0]}. Unknown required bits select
  // an invalid tuple so the shared decoder keeps all slot clocks off.
  localparam logic [12:0] INVALID = 13'h1000;
  always_comb begin
    case (enable)
      1'b0: profile = 13'b0;  // 50 MHz board clock, cfg ignored
      1'b1: case (cfg)
        3'd0: profile = 13'h1800;  // 25 MHz BP
        3'd1: profile = {2'b10, 8'd32, 1'b0, 2'd3};  // 100 MHz
        3'd2: profile = {2'b10, 8'd24, 1'b0, 2'd2};  // 150 MHz
        3'd3: profile = {2'b10, 8'd32, 1'b0, 2'd2};  // 200 MHz
        3'd4: profile = {2'b10, 8'd40, 1'b0, 2'd2};  // 250 MHz
        3'd5: profile = {2'b10, 8'd24, 1'b0, 2'd1};  // 300 MHz
        3'd6: profile = {2'b10, 8'd28, 1'b0, 2'd1};  // 350 MHz
        3'd7: profile = {2'b10, 8'd32, 1'b0, 2'd1};  // 400 MHz
        default: profile = INVALID;
      endcase
      default: profile = INVALID;
    endcase
  end
endmodule

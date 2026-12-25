// Simulation-only adapter for the unmodified ICS55 PLL_V02p2 model.
// The model checks all six supply pins. These ideal rails are local to
// simulation and are absent from the chip RTL, synthesis and ECC inputs.
`ifndef SYNTHESIS
module FramePllSim (
  input wire REFCLK, EN, BP, SELECT,
  input wire [7:0] N,
  input wire [1:0] OD,
  output wire CKOUT1, CKOUT2, CKTST
);
  wire vdd, vss;
  assign vdd = 1'b1;
  assign vss = 1'b0;
  PLL_TOP model (
    .REFCLK(REFCLK), .EN(EN), .BP(BP), .SELECT(SELECT), .N(N), .OD(OD),
    .CKOUT1(CKOUT1), .CKOUT2(CKOUT2), .CKTST(CKTST),
    .AVDD(vdd), .AVSS(vss), .DVDD(vdd), .DVSS(vss),
    .DVDD_DRV(vdd), .DVSS_DRV(vss)
  );
endmodule
`endif

// CX55 signal-pad bindings adapted from frame-rtl-export/rtl/tc_io.sv.
// Supplies and power-only pads are connected/inserted by the team backend flow.
module FrameClockPad(input wire pad, output wire clock);
  (* keep, dont_touch = "true" *)
  P65_1233_PWE u_pad (
    .E(1'b1), .XIN(pad), .XOUT(), .XC(clock),
    .VDD(), .VDDIO(), .VSS(), .VSSIO()
  );
endmodule

module FrameInputPad(input wire pad, output wire value);
  wire pad_net = pad;
  (* keep, dont_touch = "true" *)
  P65_1233_PBMUX u_pad (
    .PAD(pad_net), .C(value), .A(), .I(1'b0), .OE(1'b0), .IE(1'b1),
    .CS(1'b1), .OD(1'b0), .PU(1'b0), .PD(1'b0), .DS0(1'b0), .DS1(1'b1),
    .VDD(), .VDDIO(), .VSS(), .VSSIO()
  );
endmodule

module FrameBidirectionalPad(
  inout wire pad, input wire value_out, enable, output wire value_in
);
  (* keep, dont_touch = "true" *)
  P65_1233_PBMUX u_pad (
    .PAD(pad), .C(value_in), .A(), .I(value_out), .OE(enable), .IE(1'b1),
    .CS(1'b1), .OD(1'b0), .PU(1'b0), .PD(1'b0), .DS0(1'b0), .DS1(1'b1),
    .VDD(), .VDDIO(), .VSS(), .VSSIO()
  );
endmodule

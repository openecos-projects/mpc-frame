// ICsprout55 CDG signal pads. Supply-only cells are inserted by the backend.
module FrameClockPad(input wire pad, output wire clock);
  (* keep, dont_touch = "true" *)
  POSCXFR u_pad (.E(1'b1), .XIN(pad), .XOUT(), .XC(clock));
endmodule

module FrameInputPad(input wire pad, output wire value);
  // Isolate the weak pull network in the vendor model from the input port.
  wire pad_net = pad;
  (* keep, dont_touch = "true" *)
  PDISDU u_pad (
    .PAD(pad_net), .C(value), .IE(1'b1), .ST(1'b0), .PU(1'b0), .PD(1'b0)
  );
endmodule

module FrameBidirectionalPad(
  inout wire pad, input wire value_out, enable, output wire value_in
);
  (* keep, dont_touch = "true" *)
  PDBSDU u_pad (
    .PAD(pad), .C(value_in), .A(value_out), .OE(enable), .IE(1'b1),
    .ST(1'b0), .PU(1'b0), .PD(1'b0), .S0(1'b1), .S1(1'b1), .S2(1'b0)
  );
endmodule

// Glitch-free gate; the ICS55 v2 handoff uses the 9T LVT clock gate.

module FrameClockGate (
  input  logic clock,
  input  logic enable,
  output wire  gated_clock
);

`ifdef FRAME_CX55
  (* keep, dont_touch = "true" *)
  CKGTX1_9TLVT u_icg (.CK(clock), .E(enable), .TE(1'b0), .Q(gated_clock));
`else
  logic enable_latched;

  always_latch begin
    if (!clock)
      enable_latched = enable;
  end

  assign gated_clock = clock & enable_latched;
`endif

endmodule

// Glitch-free gate; the CX55 export uses the ICsprout55 9TSVT ICG cell.

module FrameClockGate (
  input  logic clock,
  input  logic enable,
  output wire  gated_clock
);

`ifdef FRAME_CX55
  (* keep, dont_touch = "true" *)
  CKGTX1_9TSVT u_icg (.CK(clock), .E(enable), .TE(1'b0), .Q(gated_clock));
`else
  logic enable_latched;

  always_latch begin
    if (!clock)
      enable_latched = enable;
  end

  assign gated_clock = clock & enable_latched;
`endif

endmodule

// Glitch-free gate; the CX55 export uses the supplied H7CL ICG cell.

module FrameClockGate (
  input  logic clock,
  input  logic enable,
  output wire  gated_clock
);

`ifdef FRAME_CX55
  (* keep, dont_touch = "true" *)
  ICGX1H7L u_icg (.CK(clock), .E(enable), .ECK(gated_clock));
`else
  logic enable_latched;

  always_latch begin
    if (!clock)
      enable_latched = enable;
  end

  assign gated_clock = clock & enable_latched;
`endif

endmodule

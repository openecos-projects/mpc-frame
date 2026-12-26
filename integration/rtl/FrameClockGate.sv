// Glitch-free gate; the CX55 export uses the ICsprout55 9TSVT ICG cell.

module FrameClockGate (
  input  logic clock,
  input  logic enable,
  input  logic direct,
  output wire  gated_clock,
  output wire  slot_reset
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

  // Isolation must assert reset even with the source stopped high. Only
  // delivered edges can release it. The board path gets one extra edge
  // for gate startup. The PLL path has already qualified its enable.
  (* ASYNC_REG = "TRUE" *) logic [2:0] ready;
  always_ff @(posedge gated_clock or negedge enable) begin
    if (!enable) ready <= '0;
    else ready <= {ready[1], ready[0] | !direct, 1'b1};
  end
  // Both stages advance monotonically and must agree before release.
  assign slot_reset = ~&ready[2:1];

endmodule

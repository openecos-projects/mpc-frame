// Simulation-only observation of the selected slot and resolved pad enables.
// Keep the physical FrameTop interface and its synthesis filelist unchanged.
module FrameReferenceSim (
  input wire clock, reset,
  inout wire [72:0] user_io,
  output wire slot_clock,
  output wire [53:0] gpio_drive_valid
);
  FrameTop frame (.clock(clock), .reset(reset), .user_io(user_io));
  assign slot_clock = frame.design_clock[0];
  // GPIO[53:0] corresponds to user_io[72:19] and payload[65:12].
  assign gpio_drive_valid = frame.design_reset[0] ? '0 : frame.payload_oe[65:12];
endmodule

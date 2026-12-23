// Model board drivers separately from pad readback. A host write to a top-level
// inout can be lost when a second slot causes Verilator to resolve it again.
module FrameReferenceSim (
  input wire clock, reset, drive_straps,
  input wire [12:0] pll_straps,
  input wire uart_rx,
  input wire [60:0] gpio_in, gpio_drive,
  output wire slot_clock, uart_tx, pad_error,
  output wire [60:0] gpio_pads, gpio_drive_valid
);
  tri [72:0] user_io;
  // Physical pad order: PLL/GPIO, GPIO, memory + TX, RX, slot/GPIO.
  wire [72:0] board_data = {
    reset ? pll_straps : gpio_in[53:41],
    gpio_in[40:0], 11'b0, uart_rx, reset ? 7'b0 : gpio_in[60:54]
  };
  wire [72:0] board_oe = {
    reset ? {13{drive_straps}} : gpio_drive[53:41],
    gpio_drive[40:0], 11'b0, 1'b1, reset ? {7{drive_straps}} : gpio_drive[60:54]
  };
  for (genvar i = 0; i < 73; ++i) begin : g_board
    assign user_io[i] = board_oe[i] ? board_data[i] : 1'bz;
  end

  FrameTop frame (.clock(clock), .reset(reset), .user_io(user_io));
  assign slot_clock = frame.design_clock[0];
  assign uart_tx = user_io[8];
  assign gpio_pads = {user_io[6:0], user_io[72:19]};
  assign gpio_drive_valid = frame.design_reset[0] ? '0 : frame.payload_oe[72:12];

  // Even equal-valued simultaneous drives are illegal.
  wire [72:0] chip_oe = {frame.payload_oe[65:0], frame.payload_oe[72:66]};
  assign pad_error = |(board_oe & (chip_oe | (board_data ^ user_io)));
endmodule

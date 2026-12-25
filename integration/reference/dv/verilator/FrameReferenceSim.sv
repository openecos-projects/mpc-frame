// Model board drivers separately from pad readback. A host write to a top-level
// inout can be lost when a second slot causes Verilator to resolve it again.
module FrameReferenceSim (
  input wire clock, reset,
  input wire [12:0] pll_straps,
  input wire uart_rx,
  input wire [60:0] gpio_in, gpio_drive,
  output wire slot_clock, uart_tx, pad_error,
  output wire [60:0] gpio_pads, gpio_drive_valid
);
  tri [93:0] user_io;
  wire [93:0] board_data = {21'b0, gpio_in[53:0], 11'b0, uart_rx, gpio_in[60:54]};
  wire [93:0] board_oe = {21'b0, gpio_drive[53:0], 11'b0, 1'b1, gpio_drive[60:54]};
  for (genvar i = 0; i < 94; ++i) begin : g_board
    assign user_io[i] = board_oe[i] ? board_data[i] : 1'bz;
  end

  wire mgmt_tx;
  FrameTop frame (.clock(clock), .reset(reset), .user_io(user_io),
    .slot_sel(5'd0), .pll_en(pll_straps[12]), .pll_bp(pll_straps[11]), .pll_n(pll_straps[10:3]),
    .pll_select(pll_straps[2]), .pll_od(pll_straps[1:0]), .mgmt_en(1'b0), .mgmt_rx(1'b1), .mgmt_tx(mgmt_tx));
  assign slot_clock = frame.design_clock[0];
  assign uart_tx = user_io[8];
  assign gpio_pads = {user_io[6:0], user_io[72:19]};
  assign gpio_drive_valid = frame.design_reset[0] ? '0 : frame.payload_oe[72:12];

  // Even equal-valued simultaneous drives are illegal.
  wire [93:0] chip_oe = {frame.payload_oe[93:73], frame.payload_oe[65:0], frame.payload_oe[72:66]};
  assign pad_error = |chip_oe[93:73] || |(board_oe & (chip_oe | (board_data ^ user_io)));
endmodule

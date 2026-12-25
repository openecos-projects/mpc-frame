// Dedicated hardwired configuration, optional UART management, one shared PLL.
module FrameTop (
  input wire clock, reset,
  input wire [4:0] slot_sel,
  input wire pll_en,
  input wire [2:0] pll_cfg,
  input wire mgmt_en, mgmt_rx,
  output wire mgmt_tx,
  inout wire [108:0] user_io
);

  localparam int IO_WIDTH = 109;
  localparam int DESIGN_COUNT = 32;
  localparam int DESIGN_ID_WIDTH = 5;
  localparam int CONFIG_WIDTH = 4 + DESIGN_ID_WIDTH;
  localparam int PAYLOAD_WIDTH = IO_WIDTH;

  wire [CONFIG_WIDTH-1:0] cfg_pads = {pll_en, pll_cfg, slot_sel};
  wire [CONFIG_WIDTH-1:0] pin_profile;
  wire enable_manager, rx, tx, cpu_tx;
  wire frame_clock;
  wire frame_reset;
  wire [IO_WIDTH-1:0] user_io_in;
`ifdef FRAME_CX55
  FrameClockPad u_frame_clock_pad (.pad(clock), .clock(frame_clock));
  FrameInputPad u_reset_pad (.pad(reset), .value(frame_reset));
  for (genvar i = 0; i < CONFIG_WIDTH; i++) begin : g_cfg
    FrameInputPad u_cfg_pad (.pad(cfg_pads[i]), .value(pin_profile[i]));
  end
  FrameInputPad u_mgmt_en (.pad(mgmt_en), .value(enable_manager));
  FrameInputPad u_mgmt_rx (.pad(mgmt_rx), .value(rx));
  wire tx_pad, unused_tx;
  FrameBidirectionalPad u_mgmt_tx (.pad(tx_pad), .value_in(unused_tx),
    .value_out(tx), .enable(1'b1));
  assign mgmt_tx = tx_pad;
`else
  assign pin_profile = cfg_pads;
  assign enable_manager = mgmt_en;
  assign rx = mgmt_rx;
  assign mgmt_tx = tx;
  assign frame_clock = clock;
  assign frame_reset = reset;
  assign user_io_in = user_io;
`endif

  logic [DESIGN_ID_WIDTH-1:0] design_id;
  wire [PAYLOAD_WIDTH-1:0] payload_in /* verilator split_var */;
  // A selected design may combinationally read one IO bit and drive another.
  // The resolved inout vector is otherwise reported as a false flat loop.
  /* verilator lint_off UNOPTFLAT */
  logic [PAYLOAD_WIDTH-1:0] payload_out;
  logic [PAYLOAD_WIDTH-1:0] payload_oe;
  /* verilator lint_on UNOPTFLAT */
  logic [DESIGN_COUNT-1:0] design_selected;
  logic [DESIGN_COUNT-1:0] design_clock_enable;
  logic [DESIGN_COUNT-1:0] design_reset;
  wire [DESIGN_COUNT-1:0] design_present;
  logic selection_valid;
  wire  [DESIGN_COUNT-1:0] design_clock;
  wire [DESIGN_COUNT-1:0][PAYLOAD_WIDTH-1:0] designs_io_out;
  wire [DESIGN_COUNT-1:0][PAYLOAD_WIDTH-1:0] designs_io_oe;

  wire [DESIGN_COUNT-1:0] board_reset;
  wire board_valid;
  wire [19:0] cpu_profile;
  wire [12:0] pll_config;
  wire [4:0] selected_slot;
  wire cpu_reset, cpu_run, claimed, isolate, pll_failed;
  // Keep the pin decoder off the live clock path. Both configuration
  // sources use the same isolated two-edge profile sampler.
  wire [12:0] board_profile;
  FramePllPreset u_preset (
    .enable(pin_profile[8]), .cfg(pin_profile[7:5]), .profile(board_profile)
  );
  FrameConfigControl u_config (
    .clock(frame_clock), .reset(frame_reset), .mgmt_en(enable_manager),
    .claimed(claimed), .cpu_run(cpu_run), .pins({board_profile, pin_profile[4:0]}),
    .cpu_profile(cpu_profile),
    .cpu_reset(cpu_reset), .isolate(isolate), .slot(selected_slot), .pll(pll_config)
  );
  assign tx = cpu_reset ? 1'b1 : cpu_tx;
  FrameManager u_manager (
    .clock(frame_clock), .reset(cpu_reset), .uart_rx(rx), .uart_tx(cpu_tx),
    .present(design_present), .selection_valid(selection_valid), .pll_failed(pll_failed),
    .claimed(claimed), .active(cpu_profile), .run_request(cpu_run)
  );
  FrameDesignControl #(
    .DESIGN_COUNT(DESIGN_COUNT), .DESIGN_ID_WIDTH(DESIGN_ID_WIDTH),
    .RESET_RELEASE_CYCLES(2)
  ) u_design_control (
    .clock(frame_clock), .reset(isolate),
    .async_design_id(selected_slot),
    .design_present(design_present),
    .design_id(design_id), .selection_valid(board_valid),
    .design_selected(design_selected),
    .design_clock_enable(design_clock_enable), .design_reset(board_reset)
  );

  // The assembly provides a constant occupancy mask as well as the instances.
  // Empty slots must not instantiate an ICG or load the source clock tree.
  `include "FrameMacroInstances.svh"

  wire direct, bypass, multiply;
  FramePllDecode u_decode (.profile(pll_config), .direct(direct),
    .bypass(bypass), .multiply(multiply));

  wire pll_source, pll_gate;
  wire pll_selected = (bypass || multiply) && (|design_selected);
  wire refclk, pll_enable, pll_reset;
`ifdef SYNTHESIS
  (* keep, dont_touch = "true" *)
  PLL_TOP u_pll (
    // Leave all six terminals open for the chip-level power plan.
    .AVDD(), .AVSS(), .DVDD(), .DVSS(), .DVDD_DRV(), .DVSS_DRV(),
`else
  FramePllSim u_pll (
`endif
    .REFCLK(refclk), .EN(pll_enable), .BP(bypass),
    .N(multiply ? pll_config[10:3] : 8'd32), .SELECT(multiply && pll_config[2]),
    .OD(multiply ? pll_config[1:0] : 2'b11),
    .CKOUT1(pll_source), .CKOUT2(), .CKTST()
  );
  FramePllControl u_pll_control (
    .board_clock(frame_clock), .request(pll_selected),
    .pll_clock(pll_source), .reference_clock(refclk),
    .pll_enable(pll_enable), .gate_enable(pll_gate), .slot_reset(pll_reset), .failed(pll_failed)
  );
  // The source changes only during isolation with all gates closed.
  // A bad tuple leaves EN, REFCLK, all slot gates and pad enables off.
  wire clock_source = direct ? frame_clock : pll_source;
  wire [DESIGN_COUNT-1:0] clock_enable = direct ? design_clock_enable :
    (design_selected & {DESIGN_COUNT{pll_gate}});
  assign design_reset = direct ? board_reset :
    (~design_selected | {DESIGN_COUNT{pll_reset}});
  assign selection_valid = board_valid && (direct || (pll_selected && !pll_reset));

  genvar clock_index;
  generate
    for (clock_index = 0; clock_index < DESIGN_COUNT; clock_index++) begin : g_design_clock
      if (DESIGN_PRESENT[clock_index]) begin : g_present
        FrameClockGate u_clock_gate (
          .clock(clock_source),
          .enable(clock_enable[clock_index]),
          .gated_clock(design_clock[clock_index])
        );
      end else begin : g_empty
        assign design_clock[clock_index] = 1'b0;
      end
    end
  endgenerate

  DesignIoMux #(
    .IO_WIDTH(PAYLOAD_WIDTH), .DESIGN_COUNT(DESIGN_COUNT),
    .DESIGN_ID_WIDTH(DESIGN_ID_WIDTH), .DESIGN_PRESENT(DESIGN_PRESENT)
  ) u_design_io_mux (
    .select_enable(selection_valid), .design_id(design_id),
    .designs_out(designs_io_out), .designs_oe(designs_io_oe),
    .io_out(payload_out), .io_oe(payload_oe)
  );

  // The first 73 pads carry the fixed slot-0 peripheral map. The
  // remaining 36 connect straight through, independent of selector width.
  for (genvar pad_index = 0; pad_index < IO_WIDTH; pad_index++) begin : g_frame_io
    localparam int BIT_INDEX = pad_index < 73 ? (pad_index + 66) % 73 : pad_index;
    assign payload_in[BIT_INDEX] = user_io_in[pad_index];
`ifdef FRAME_CX55
    FrameBidirectionalPad u_user_io_pad (
      .pad(user_io[pad_index]), .value_in(user_io_in[pad_index]),
      .value_out(payload_out[BIT_INDEX]), .enable(payload_oe[BIT_INDEX])
    );
`else
    assign user_io[pad_index] = payload_oe[BIT_INDEX] ? payload_out[BIT_INDEX] : 1'bz;
`endif
  end

endmodule

// mpc-frame chip top-level.
// user_io[6:0] is sampled while reset is asserted and selects one of 128 designs.

module FrameTop (
  input  logic               clock,
  input  logic               reset,
  inout  wire [72:0] user_io
);

  localparam int IO_WIDTH = 73;
  localparam int DESIGN_COUNT = 128;
  localparam int DESIGN_ID_WIDTH = 7;
  localparam int PAYLOAD_WIDTH = IO_WIDTH - DESIGN_ID_WIDTH;

  wire frame_clock;
  wire frame_reset;
  wire [IO_WIDTH-1:0] user_io_in;
`ifdef FRAME_CX55
  FrameClockPad u_frame_clock_pad (.pad(clock), .clock(frame_clock));
  FrameInputPad u_reset_pad (.pad(reset), .value(frame_reset));
`else
  assign frame_clock = clock;
  assign frame_reset = reset;
  assign user_io_in = user_io;
`endif

  logic [DESIGN_ID_WIDTH-1:0] design_id;
  logic [PAYLOAD_WIDTH-1:0] payload_in;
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

  assign payload_in = user_io_in[IO_WIDTH-1:DESIGN_ID_WIDTH];

  wire [DESIGN_COUNT-1:0] board_reset;
  wire board_valid;
  FrameDesignControl #(
    .DESIGN_COUNT(DESIGN_COUNT), .DESIGN_ID_WIDTH(DESIGN_ID_WIDTH),
    .RESET_RELEASE_CYCLES(2)
  ) u_design_control (
    .clock(frame_clock), .reset(frame_reset),
    .async_design_id(user_io_in[DESIGN_ID_WIDTH-1:0]),
    .design_present(design_present),
    .design_id(design_id), .selection_valid(board_valid),
    .design_selected(design_selected),
    .design_clock_enable(design_clock_enable), .design_reset(board_reset)
  );

  // The assembly provides a constant occupancy mask as well as the instances.
  // Empty slots must not instantiate an ICG or load the source clock tree.
  `include "FrameMacroInstances.svh"

  // The external drivers release [72:60] at reset deassertion. Keep
  // the mux select and the PLL programming frozen until the next reset.
  (* ASYNC_REG = "TRUE" *) logic [12:0] straps_meta, straps;
  always_ff @(posedge frame_clock) begin
    if (frame_reset) begin
      straps_meta <= user_io_in[72:60];
      straps <= straps_meta;
    end
  end
  wire pll_en = straps[12];
  wire pll_bp = straps[11];
  wire [7:0] pll_n = straps[10:3];
  wire pll_select = straps[2];
  wire [1:0] pll_od = straps[1:0];

  // REFCLK = 25 MHz, VCO = 500..1200 MHz, N >= 17. Ignore unused
  // pins in direct and BP modes. Unknown required bits fail closed in sim.
  logic direct, bypass, multiply;
  always_comb begin
    direct = 0;
    bypass = 0;
    multiply = 0;
    case (pll_en)
      1'b0: direct = 1;
      1'b1: case (pll_bp)
        1'b1: bypass = 1;
        1'b0: case (pll_od)
          2'd0, 2'd1, 2'd2, 2'd3: begin
            if ((!pll_select && pll_n >= 20 && pll_n <= 48) ||
                ( pll_select && pll_n >= 17 && pll_n <= 24)) multiply = 1;
          end
          default: ;
        endcase
        default: ;
      endcase
      default: ;
    endcase
  end

  wire pll_source, pll_gate;
  wire pll_selected = (bypass || multiply) && (|design_selected);
  wire refclk, pll_enable, pll_reset;
`ifndef SYNTHESIS
  wire pll_vdd, pll_vss;
  assign pll_vdd = 1'b1;
  assign pll_vss = 1'b0;
`endif
  (* keep, dont_touch = "true" *)
  PLL_TOP u_pll (
    .REFCLK(refclk), .EN(pll_enable), .BP(bypass),
    .N(multiply ? pll_n : 8'd32), .SELECT(multiply && pll_select),
    .OD(multiply ? pll_od : 2'b11),
    .CKOUT1(pll_source), .CKOUT2(), .CKTST(),
`ifdef SYNTHESIS
    // Power terminals are connected by the physical global_connect rules.
    .AVDD(), .AVSS(), .DVDD(), .DVSS(), .DVDD_DRV(), .DVSS_DRV()
`else
    .AVDD(pll_vdd), .AVSS(pll_vss), .DVDD(pll_vdd), .DVSS(pll_vss),
    .DVDD_DRV(pll_vdd), .DVSS_DRV(pll_vss)
`endif
  );
  FramePllControl u_pll_control (
    .board_clock(frame_clock), .request(pll_selected),
    .pll_clock(pll_source), .reference_clock(refclk),
    .pll_enable(pll_enable), .gate_enable(pll_gate), .slot_reset(pll_reset)
  );
  // The source changes only under external reset with all gates closed.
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

`ifdef FRAME_CX55
  for (genvar pad_index = 0; pad_index < IO_WIDTH; pad_index++) begin : g_frame_io
    if (pad_index < DESIGN_ID_WIDTH) begin : g_select
      FrameInputPad u_user_io_pad (.pad(user_io[pad_index]), .value(user_io_in[pad_index]));
    end else begin : g_payload
      FrameBidirectionalPad u_user_io_pad (
        .pad(user_io[pad_index]), .value_in(user_io_in[pad_index]),
        .value_out(payload_out[pad_index-DESIGN_ID_WIDTH]),
        .enable(payload_oe[pad_index-DESIGN_ID_WIDTH])
      );
    end
  end
`else
  genvar payload_index;
  generate
    for (payload_index = DESIGN_ID_WIDTH; payload_index < IO_WIDTH; payload_index++) begin : g_payload_io
      localparam int payload_bit = payload_index - DESIGN_ID_WIDTH;
      assign user_io[payload_index] = payload_oe[payload_bit]
        ? payload_out[payload_bit]
        : 1'bz;
    end
  endgenerate
`endif

endmodule

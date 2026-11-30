  // Slot 0 is reserved by the frame contract. Slot 2 is a synthetic design
  // that drives payload bit 0 so the TB can deliberately create contention.
  localparam logic [DESIGN_COUNT-1:0] DESIGN_PRESENT = DESIGN_COUNT'(5);
  assign design_present = DESIGN_PRESENT;

  for (genvar design_index = 0; design_index < DESIGN_COUNT; design_index++) begin : gen_design
    assign designs_io_out[design_index] = '0;
    if (design_index == 2) begin : gen_contention_source
      assign designs_io_oe[design_index] = PAYLOAD_WIDTH'(1);
    end else begin : gen_inactive_slot
      assign designs_io_oe[design_index] = '0;
    end
  end

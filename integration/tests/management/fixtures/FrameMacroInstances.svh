// Only slot 0 is present. Exercise output isolation even if it always drives.
localparam logic [31:0] DESIGN_PRESENT = 32'd1;
assign design_present = DESIGN_PRESENT;
for (genvar id = 0; id < 32; id++) begin : g_fixture
  assign designs_io_out[id] = id == 0 ? 109'd1 : 109'd0;
  assign designs_io_oe[id] = id == 0 ? 109'd1 : 109'd0;
end

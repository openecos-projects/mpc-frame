// Only slot 0 is present. Exercise output isolation even if it always drives.
localparam logic [127:0] DESIGN_PRESENT = 128'd1;
assign design_present = DESIGN_PRESENT;
for (genvar id = 0; id < 128; id++) begin : g_fixture
  assign designs_io_out[id] = id == 0 ? 73'd1 : 73'd0;
  assign designs_io_oe[id] = id == 0 ? 73'd1 : 73'd0;
end

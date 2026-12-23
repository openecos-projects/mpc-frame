// Select one design's payload IO. Unselected designs cannot drive the bus.

module DesignIoMux #(
  parameter int IO_WIDTH = 73,
  parameter int DESIGN_COUNT = 128,
  parameter int DESIGN_ID_WIDTH = 7,
  parameter logic [DESIGN_COUNT-1:0] DESIGN_PRESENT = '1
) (
  input  logic select_enable,
  input  logic [DESIGN_ID_WIDTH-1:0] design_id,
  input  wire [DESIGN_COUNT-1:0][IO_WIDTH-1:0] designs_out,
  input  wire [DESIGN_COUNT-1:0][IO_WIDTH-1:0] designs_oe,
  output logic [IO_WIDTH-1:0] io_out,
  output logic [IO_WIDTH-1:0] io_oe
);

  // Predecode small assemblies. With many slots the individual comparisons
  // give ABC a shorter payload path in the 9TSVT mapping.
  localparam bit SPARSE = $countones(DESIGN_PRESENT) <= 4;
  logic [DESIGN_COUNT-1:0] selected;

  if (SPARSE) begin : g_sparse
    always_comb begin
      selected = '0;
      if (select_enable && int'(design_id) < DESIGN_COUNT)
        selected[design_id] = 1'b1;
    end
  end else begin : g_dense
    for (genvar i = 0; i < DESIGN_COUNT; i++) begin : g_slot
      assign selected[i] = select_enable && design_id == i[DESIGN_ID_WIDTH-1:0];
    end
  end

  always_comb begin
    io_out = '0;
    io_oe = '0;
    for (int index = 0; index < DESIGN_COUNT; index++) begin
      if (DESIGN_PRESENT[index] && selected[index]) begin
        io_out = designs_out[index];
        io_oe = designs_oe[index];
      end
    end
  end

endmodule

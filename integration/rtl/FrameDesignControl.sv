// Sample the selector during isolation and decode only occupied slots.

module FrameDesignControl #(
  parameter int DESIGN_COUNT = 32,
  parameter int DESIGN_ID_WIDTH = 5
) (
  input  logic                       clock,
  input  logic                       reset,
  input  logic [DESIGN_ID_WIDTH-1:0] async_design_id,
  input  logic [DESIGN_COUNT-1:0]    design_present,
  output wire  [DESIGN_ID_WIDTH-1:0] design_id,
  output logic [DESIGN_COUNT-1:0]    design_selected
);

  (* ASYNC_REG = "TRUE" *) logic [DESIGN_ID_WIDTH-1:0] design_id_meta;
  (* ASYNC_REG = "TRUE" *) logic [DESIGN_ID_WIDTH-1:0] design_id_sync;

  // The external selector must remain stable for at least two clock edges before
  // reset is released. Sampling stops while the selected design is running.
  always_ff @(posedge clock) begin
    if (reset) begin
      design_id_meta <= async_design_id;
      design_id_sync <= design_id_meta;
    end
  end

  assign design_id = design_id_sync;

  always_comb begin
    design_selected = '0;
    if (!reset && (int'(design_id) < DESIGN_COUNT) && design_present[design_id])
      design_selected[design_id] = 1'b1;
  end

endmodule

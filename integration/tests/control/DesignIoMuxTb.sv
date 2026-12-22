// Icarus checks both occupancy paths and four-state isolation.
module DesignIoMuxTb;
  timeunit 1ns; timeprecision 1ps;
  logic enable;
  logic [6:0] id;
  logic [127:0][7:0] data, oe;
  wire [7:0] dense_data, dense_oe, sparse_data, sparse_oe, small_data, small_oe;
  localparam logic [127:0] PRESENT = 128'h80000000000000008000000000000003;

  DesignIoMux #(.IO_WIDTH(8)) dense(enable, id, data, oe, dense_data, dense_oe);
  DesignIoMux #(.IO_WIDTH(8), .DESIGN_PRESENT(PRESENT)) sparse(
    enable, id, data, oe, sparse_data, sparse_oe);
  DesignIoMux #(.IO_WIDTH(8), .DESIGN_COUNT(5), .DESIGN_ID_WIDTH(3),
                .DESIGN_PRESENT(5'b10001)) partial(
    enable, id[2:0], data[4:0], oe[4:0], small_data, small_oe);

  task automatic expect_idle;
    #1;
    if ({dense_data, dense_oe, sparse_data, sparse_oe, small_data, small_oe} !== '0)
      $fatal(1, "output leaked with enable=%b id=%b", enable, id);
  endtask

  initial begin
    enable = 1;
    for (int i = 0; i < 128; i++) begin
      id = i[6:0];
      data = 'x;
      oe = 'z;
      data[i] = i[7:0];
      oe[i] = ~i[7:0];
      #1;
      if ({dense_data, dense_oe} !== {data[i], oe[i]})
        $fatal(1, "dense selector %0d", i);
      if ({sparse_data, sparse_oe} !== (PRESENT[i] ? {data[i], oe[i]} : 16'b0))
        $fatal(1, "sparse selector %0d", i);
      if (i < 8 && {small_data, small_oe} !== ((i == 0 || i == 4) ? {data[i], oe[i]} : 16'b0))
        $fatal(1, "partial selector %0d", i);
    end
    id = 0;
    data[0] = 8'b1xz010zz;
    oe[0] = 8'bxz100101;
    #1;
    if ({dense_data, dense_oe} !== {data[0], oe[0]} ||
        {sparse_data, sparse_oe} !== {data[0], oe[0]})
      $fatal(1, "selected X/Z lost");
    enable = 0; expect_idle();
    enable = 1'bx; expect_idle();
    enable = 1; id = 7'b000000x; expect_idle();
    id = 'z; expect_idle();
    $display("IO MUX FOUR-STATE PASS");
    $finish;
  end
endmodule

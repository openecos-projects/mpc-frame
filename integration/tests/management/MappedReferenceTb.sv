// The ECC simulation view omits supply connections. Provide the behavioral
// model's power rails and observe the slot ICG and package signals.
module MappedReferenceTb;
  timeunit 1ns; timeprecision 1ps;
  localparam integer TICKS = 434;
  logic clock = 0, reset = 1, mgmt_en = 0;
  tri [72:0] user_io;
  assign user_io[7] = 1'b1;
  assign user_io[12] = 1'b0;
  logic [6:0] slot_sel = 127;
  logic [12:0] pins = 0;
  `include "Host.svh"
  FrameTop dut(.pll_en(pins[12]), .pll_bp(pins[11]), .pll_n(pins[10:3]),
    .pll_select(pins[2]), .pll_od(pins[1:0]), .*);
  assign dut.u_pll.AVDD=1;
  assign dut.u_pll.DVDD=1;
  assign dut.u_pll.DVDD_DRV=1;
  assign dut.u_pll.AVSS=0;
  assign dut.u_pll.DVSS=0;
  assign dut.u_pll.DVSS_DRV=0;
  always #10 clock = !clock;
  // Observe the mapped ICG pin and verify a real flash read on the board pins.
  wire slot_clock = dut.\g_design_clock[0].g_present.u_clock_gate.u_icg .Q;
  task automatic boot(input time period);
    time stamp;
    logic [31:0] bits;
    @(posedge slot_clock);
    repeat (8) begin
      stamp = $time;
      @(posedge slot_clock);
      if ($time-stamp != period) $fatal(1,"wrong slot-0 clock");
    end
    wait (user_io[10] === 1'b1);
    @(negedge user_io[10]);
    repeat (32) begin
      @(posedge user_io[9]);
      if (user_io[10] !== 0) $fatal(1,"unexpected CS release");
      bits = {bits[30:0],user_io[11]};
    end
    if (bits !== 32'h03000000 || user_io[8] !== 1'b1)
      $fatal(1,"slot-0 boot command %h, UART TX %b",bits,user_io[8]);
    $display("MAPPED REFERENCE XIP PASS %0d ns",period);
    $fflush();
  endtask
  task automatic pin_reset(input logic manager, input logic [6:0] slot,
                           input logic [12:0] profile);
    @(negedge clock);
    reset = 1;
    repeat (20) @(negedge clock);
    mgmt_en = manager;
    slot_sel = slot;
    pins = profile;
    repeat (4) @(negedge clock);
    reset = 0;
  endtask
  initial begin
    // Enabling an idle manager preserves the hardwired BP choice.
    pin_reset(1,0,13'h1800);
    boot(40);
    // Exercise the dedicated N, SELECT and OD pads with a non-default VCO.
    pin_reset(0,0,{2'b10,8'd20,1'b1,2'd2});
    boot(4);
    pin_reset(0,127,0);
    repeat (20) @(negedge clock);
    if (user_io[11:8] !== 4'bzzzz || slot_clock !== 0) $fatal(1,"empty hardwired slot");
    mgmt_en = 1;
    repeat (200) @(negedge clock);
    command(32'h10088180,32'h88180);
    if (user_io[11:8] !== 4'bzzzz || slot_clock !== 0) $fatal(1,"STAGE took ownership");
    fork
      command(32'h20000000,32'h88180);
      boot(10);
    join
    slot_sel = 0;
    repeat (8) @(negedge clock);
    mgmt_en = 0;
    repeat (10) @(negedge clock);
    if (user_io[11:8] !== 4'bzzzz || slot_clock !== 0) $fatal(1,"mask isolation");
    boot(20);
    $display("ECC MAPPED MANAGEMENT / SLOT 0 PASS");
    $finish;
  end
  initial begin #3000000; $fatal(1,"timeout"); end
endmodule

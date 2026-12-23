// A 100 MHz user and optional peer, a 50 MHz user and the optional reference SoC.
module UserPllTb #(
  parameter bit HAS_BOARD = 1,
  parameter bit HAS_PEER = 0,
  parameter bit HAS_REFERENCE = 0,
  parameter bit REF_PLL = 0
);
  timeunit 1ns; timeprecision 1ps;
  logic clock = 0, reset = 1;
  logic [6:0] id = 42;
  logic drive_user = 0, drive_ref = 0;
  tri [72:0] user_io;
  assign user_io[6:0] = id;
  assign user_io[9] = drive_user ? 1'b1 : 1'bz;
  assign user_io[7] = drive_ref ? 1'b1 : 1'bz;
  assign user_io[12] = drive_ref ? 1'b0 : 1'bz;
  FrameTop dut(.*);
  always #10 clock = !clock;

  int current = -1, edges = 0;
  time released, previous;
  for (genvar i = 0; i < 128; ++i) begin : g_monitor
    always @(posedge dut.design_clock[i]) begin
      if (!reset) begin
        if (i != current) $fatal(1, "inactive slot %0d clocked", i);
        if (i == 42 || i == 127 || (i == 0 && REF_PLL)) begin
          if ($time - released < 20480) $fatal(1, "early PLL clock");
          if (edges && $time - previous != 10) $fatal(1, "PLL clock period");
        end else if (edges && $time - previous != 20) $fatal(1, "board clock period");
        if (edges < 2 && dut.design_reset[i] !== 1) $fatal(1, "early reset release");
        previous = $time;
        edges++;
      end
    end
  end

  task automatic select_slot(input int slot);
    @(negedge clock);
    drive_user = 0;
    drive_ref = 0;
    reset = 1;
    #2 id = slot[6:0];
    repeat (20) @(negedge clock);
    if (dut.design_reset !== '1 || dut.design_clock !== 0 || dut.pll_enable !== 0 ||
        user_io[72:7] !== {66{1'bz}}) $fatal(1, "isolation under reset");
    current = slot;
    edges = 0;
    drive_user = slot == 42 || slot == 127 || slot == 7;
    drive_ref = slot == 0;
    released = $time;
    reset = 0;
  endtask

  task automatic user_test(input int slot);
    select_slot(slot);
    wait (dut.selection_valid === 1);
    #1;
    if (edges != (slot == 7 ? 3 : 2) || dut.pll_enable !== (slot != 7)) $fatal(1, "source or release");
    if (dut.design_reset !== ~(128'd1 << slot)) $fatal(1, "unselected slot released");
    id = slot == 7 ? 42 : 7;
    for (int n = 1; n <= 32; ++n) begin
      @(posedge dut.design_clock[slot]);
      #1;
      if (user_io[8:7] !== {1'b1, n[0]}) $fatal(1, "loopback/heartbeat slot %0d", slot);
    end
    $display("USER SLOT %0d PASS period %0d ns", slot, slot == 7 ? 20 : 10);
  endtask

  initial begin
    select_slot(42);
    repeat (600) @(negedge clock);
    if (edges || dut.selection_valid !== 0 || dut.payload_oe !== 0 || dut.pll_enable !== 1)
      $fatal(1, "startup isolation");
    select_slot(1);
    repeat (1100) @(negedge clock);
    if (edges || dut.pll_enable !== 0 || user_io[72:7] !== {66{1'bz}})
      $fatal(1, "empty slot enabled");
    if (HAS_BOARD) user_test(7);
    user_test(42);
    @(negedge dut.design_clock[42]);
    force dut.pll_source = 1'b0;
    repeat (40) @(negedge clock);
    if (dut.design_reset !== '1 || dut.payload_oe !== 0 || user_io[8:7] !== 2'bzz)
      $fatal(1, "missing clock did not isolate the active slot");
    release dut.pll_source;
    repeat (60) @(negedge clock);
    if (dut.selection_valid !== 0 || dut.design_clock !== 0) $fatal(1, "fault not sticky");
    if (HAS_PEER) user_test(127);
    if (HAS_REFERENCE) begin
      select_slot(0);
      wait (dut.selection_valid === 1);
      repeat (40) @(negedge dut.design_clock[0]);
      if (dut.pll_enable !== REF_PLL || dut.design_reset[42] !== 1)
        $fatal(1, "reference sharing");
      $display("REFERENCE PASS period %0d ns", REF_PLL ? 10 : 20);
    end
    user_test(42);
    if (HAS_BOARD) user_test(7);
    $display("USER PLL PASS");
    $finish;
  end
  initial begin #200000; $fatal(1, "timeout"); end
endmodule

// One assembly, one PLL, no per-slot frequency metadata. All changes go
// through real package pins with the same user RTL throughout the test.
module UserPllTb #(
  parameter bit HAS_SLOT7 = 1,
  parameter bit HAS_SLOT31 = 0,
  parameter bit HAS_REFERENCE = 0,
  parameter bit REF_PLL = 0,
  parameter bit DRIVE_HIGH_PINS = 0,
  parameter integer TICKS = 434
);
  timeunit 1ns; timeprecision 1ps;
  localparam logic [12:0] DIRECT = 13'h0fff; // unused fields deliberately set
  localparam logic [12:0] BYPASS = 13'h1800; // N=0 ignored
  localparam logic [12:0] FAST = {2'b10, 8'd32, 1'b0, 2'd3};
  logic clock = 0, reset = 1;
  logic [4:0] id = 1;
  logic [6:0] slot_pattern = 0;
  logic [12:0] straps = DIRECT, pattern = 0;
  logic drive_user = 0, drive_ref = 0, drive_inputs = 0;
  tri [93:0] user_io;
  assign user_io[6:0] = drive_inputs ? slot_pattern : 7'bz;
  // The output fixture forwards seven independent inputs onto pads 0..6.
  assign user_io[17:11] = drive_user && DRIVE_HIGH_PINS ? slot_pattern : 7'bz;
  assign user_io[9] = drive_user ? 1'b1 : 1'bz;
  assign user_io[7] = drive_ref ? 1'b1 : 1'bz;
  assign user_io[12] = drive_ref ? 1'b0 : 1'bz;
  assign user_io[72:60] = drive_inputs ? pattern : 13'bz;
  logic [20:0] upper_pattern = 0;
  assign user_io[38:18] = drive_user && DRIVE_HIGH_PINS ? upper_pattern : 21'bz;
  assign user_io[93:73] = drive_inputs ? upper_pattern : 21'bz;
  logic mgmt_en = 0;
  `include "Host.svh"
  FrameTop dut (.clock(clock), .reset(reset), .user_io(user_io),
    .slot_sel(id), .pll_en(straps[12]), .pll_bp(straps[11]), .pll_n(straps[10:3]),
    .pll_select(straps[2]), .pll_od(straps[1:0]), .mgmt_en(mgmt_en), .mgmt_rx(mgmt_rx), .mgmt_tx(mgmt_tx));
  // Override only the test instance. Keep the board and PLL clocks real.
  defparam dut.u_manager.uart.BIT_CYCLES = TICKS;
  always #10 clock = !clock;

  // Check hardwired, BP and UART starts at the PLL terminals.
  time first_ref = 0;
  always @(negedge dut.pll_selected) first_ref = 0;
  always @(posedge dut.refclk)
    if (first_ref == 0) first_ref = $time;
  always @(posedge dut.pll_enable)
    if (first_ref == 0 || $time - first_ref < 80 || dut.refclk !== 0)
      $fatal(1, "PLL enabled before two complete reference periods and a falling edge");

  int current = -1, edges = 0;
  realtime released, previous, period;
  for (genvar i = 0; i < 32; ++i) begin : g_monitor
    always @(posedge dut.design_clock[i]) begin
      if (!reset) begin
        if (i != current || period == 0) $fatal(1, "unexpected slot %0d clock", i);
        if (straps[12] && $realtime - released < 20480) $fatal(1, "early PLL clock");
        if (edges && ($realtime-previous < period-0.002 || $realtime-previous > period+0.002))
          $fatal(1, "period %f ns, expected %f", $realtime-previous, period);
        if (edges < 2 && dut.design_reset[i] !== 1) $fatal(1, "early reset release");
        previous = $realtime;
        edges++;
      end
    end
  end

  task automatic select_slot(input int slot, input logic [12:0] value, input realtime ns);
    @(negedge clock);
    drive_inputs = 0;
    drive_user = 0;
    drive_ref = 0;
    reset = 1;
    #2 id = ~slot[4:0];
    // Config is allowed to change while reset is high.
    @(negedge clock);
    if (dut.payload_oe !== 0 || user_io[93:60] !== 34'bz || user_io[6:0] !== 7'bz) $fatal(1, "payload bus not released");
    repeat (17) @(negedge clock);
    id = slot[4:0];
    straps = value;
    repeat (2) @(negedge clock);
    if (dut.design_id !== slot[4:0] || dut.design_reset !== '1 ||
        dut.design_clock !== 0 || dut.pll_enable !== 0 ||
        dut.payload_oe !== 0 || user_io[59:7] !== {53{1'bz}}) $fatal(1, "reset isolation");
    current = slot;
    period = ns;
    edges = 0;
    drive_user = slot == 1 || slot == 31 || slot == 7;
    drive_ref = slot == 0;
    released = $realtime;
    reset = 0;
  endtask

  task automatic isolated(input int slot, input logic [12:0] value);
    select_slot(slot, value, 0);
    repeat (1100) @(negedge clock);
    if (edges || dut.pll_enable !== 0 || dut.refclk !== 0 || dut.selection_valid !== 0 ||
        dut.design_reset !== '1 || dut.payload_oe !== 0 || user_io[93:60] !== 34'bz || user_io[6:0] !== 7'bz)
      $fatal(1, "invalid configuration or empty slot enabled");
  endtask

  task automatic user_test(input int slot, input logic [12:0] value, input realtime ns);
    select_slot(slot, value, ns);
    wait (dut.selection_valid === 1);
    #0.1;
    if (edges != (value[12] ? 2 : 3) || dut.pll_enable !== value[12])
      $fatal(1, "slot %d release, edges %d EN %b", slot, edges, dut.pll_enable);
    if (dut.design_reset !== ~(32'd1 << slot)) $fatal(1, "unselected slot released");
    if (dut.u_pll.BP !== (&value[12:11])) $fatal(1, "wrong BP pin");
    if (value[12:11] == 2'b10 &&
        {dut.u_pll.N, dut.u_pll.SELECT, dut.u_pll.OD} !== value[10:0])
      $fatal(1, "wrong integer pins");
    id = slot == 7 ? 1 : 7;
    drive_inputs = !DRIVE_HIGH_PINS;
    for (int n = 1; n <= 96; ++n) begin
      upper_pattern = 21'b1 << (n % 21);
      slot_pattern = 7'b1 << (n % 7);
      if (n >= 8) slot_pattern = n[6:0];
      pattern = n[0] ? 13'h1fff : 13'd0;
      @(posedge dut.design_clock[slot]);
      #0.1;
      if (user_io[8:7] !== {1'b1, n[0]}) $fatal(1, "loopback/heartbeat slot %0d", slot);
      if (dut.design_id !== slot[4:0] || dut.payload_in[72:66] !== slot_pattern ||
          user_io[6:0] !== slot_pattern || dut.payload_oe[72:66] !== {7{DRIVE_HIGH_PINS}})
        $fatal(1, "runtime selection or pad mapping changed, slot %0d", slot);
      if (user_io[93:73] !== upper_pattern || dut.payload_in[93:73] !== upper_pattern ||
          dut.payload_oe[93:73] !== {21{DRIVE_HIGH_PINS}})
        $fatal(1, "upper user pad mapping at slot %0d", slot);
      if (dut.pll_config !== value || dut.payload_in[65:53] !== pattern ||
          user_io[72:60] !== pattern || dut.payload_oe[65:53] !== {13{DRIVE_HIGH_PINS}})
        $fatal(1, "strap freeze or user IO ownership");
      if (!value[12] && (dut.refclk !== 0 || dut.pll_enable !== 0)) $fatal(1, "PLL not off");
    end
    $display("USER SLOT %0d PASS straps %h period %f ns", slot, value, ns);
  endtask

  // Exercise the same exported user design via the package UART, then
  // recover on the hardwired board clock without CPU participation.
  task automatic uart_user;
    $display("USER UART START %0d clocks/bit", TICKS);
    $fflush();
    isolated(2, DIRECT);
    mgmt_en = 1;
    repeat (250) @(negedge clock);
    command(32'h10088081,32'h88081); // 400 MHz, slot 1
    if (dut.selection_valid !== 0 || dut.payload_oe !== 0) $fatal(1, "premature takeover");
    current = 1;
    drive_user = 1;
    period = 2.5;
    edges = 0;
    command(32'h20000000,32'h88081);
    if (dut.selection_valid !== 1 || dut.pll_config !== 13'h1101 || edges < 100 ||
        user_io[8] !== 1'b1) $fatal(1, "UART user clock or IO");
    id = 1;
    repeat (3) @(negedge clock);
    mgmt_en = 0;
    wait (dut.isolate === 1);
    @(negedge clock);
    if (dut.payload_oe !== 0) $fatal(1, "manual mask failed to isolate user");
    period = 20;
    edges = 0;
    repeat (50) @(negedge clock);
    if (dut.selection_valid !== 1 || dut.pll_enable !== 0 || edges < 10 ||
        user_io[8] !== 1'b1) $fatal(1, "hardwired user recovery");
    $display("USER UART PASS %0d clocks/bit, slot 1, 400 MHz takeover and 50 MHz recovery", TICKS);
  endtask

  // Compare before division so fractional outputs cannot pass by truncation.
  function automatic bit legal_tuple(input int n, sel, od);
    int vco;
    vco = 25 * n * (1 + sel);
    if (n < 17 || vco < 500 || vco > 1200) return 0;
    for (int mhz = 100; mhz <= 400; mhz += 50)
      if (vco == (mhz << od)) return 1;
    return 0;
  endfunction

  task automatic check_decode;
    int legal;
    logic expected;
    @(negedge clock);
    reset = 1;
    drive_inputs = 0;
    drive_user = 0;
    @(negedge clock);
    legal = 0;
    for (int word = 0; word < 8192; ++word) begin
      id = word[4:0];
      straps = word[12:0];
      repeat (2) @(negedge clock);
      expected = word[12:11] == 2'b10 && legal_tuple(word[10:3], word[2], word[1:0]);
      if (expected) legal++;
      if (dut.design_id !== id || dut.pll_config !== straps || dut.direct !== !word[12] ||
          dut.bypass !== (&word[12:11]) || dut.multiply !== expected ||
          dut.payload_oe !== 0 || dut.pll_enable !== 0 || dut.design_clock !== 0 ||
          dut.design_reset !== '1) $fatal(1, "strap decode %h", straps);
    end
    if (legal != 13) $fatal(1, "valid tuple count %d", legal);
    $display("STRAP DECODE PASS 8192 words, 13 legal multiplier tuples");
  endtask

  initial begin
    select_slot(1, FAST, 10);
    repeat (600) @(negedge clock);
    if (edges || dut.selection_valid !== 0 || dut.payload_oe !== 0 || dut.pll_enable !== 1)
      $fatal(1, "startup isolation");
    isolated(2, FAST);
    isolated(1, {2'b10, 8'd19, 1'b0, 2'd3});
    isolated(1, {2'b10, 8'd49, 1'b0, 2'd3});
    isolated(1, {2'b10, 8'd16, 1'b1, 2'd2});
    isolated(1, {2'b10, 8'd25, 1'b1, 2'd2});
    isolated(1, {2'b10, 8'd20, 1'b0, 2'd3}); // 62.5 MHz
    isolated(1, {2'b10, 8'd20, 1'b1, 2'd3}); // 125 MHz
    isolated(1, {2'b10, 8'd17, 1'b1, 2'd2}); // 212.5 MHz
    isolated(1, {2'b10, 8'd36, 1'b0, 2'd1}); // 450 MHz
    isolated(1, {2'b10, 8'd24, 1'b1, 2'd0}); // 1200 MHz
    isolated(1, 13'bz);
    isolated(1, {FAST[12:2], 2'bxx});
    if (HAS_SLOT7) user_test(7, DIRECT, 20);
    user_test(1, DIRECT, 20);
    user_test(1, BYPASS, 40);
    user_test(1, FAST, 10);
    @(negedge dut.design_clock[1]);
    drive_inputs = 0;
    force dut.pll_source = 1'b0;
    repeat (40) @(negedge clock);
    if (dut.design_reset !== '1 || dut.payload_oe !== 0 || user_io[8:7] !== 2'bzz || user_io[6:0] !== 7'bz)
      $fatal(1, "missing clock did not isolate the active slot");
    release dut.pll_source;
    repeat (60) @(negedge clock);
    if (dut.selection_valid !== 0 || dut.design_clock !== 0) $fatal(1, "fault not sticky");
    user_test(1, {2'b10, 8'd24, 1'b0, 2'd2}, 1000.0/150);
    user_test(1, {2'b10, 8'd32, 1'b0, 2'd2}, 5);
    user_test(1, {2'b10, 8'd20, 1'b1, 2'd2}, 4);
    user_test(1, {2'b10, 8'd24, 1'b1, 2'd2}, 1000.0/300);
    user_test(1, {2'b10, 8'd28, 1'b0, 2'd1}, 1000.0/350);
    user_test(1, {2'b10, 8'd32, 1'b0, 2'd1}, 2.5);
    repeat (100) @(negedge clock);
    if (!dut.selection_valid) $fatal(1, "400 MHz activity aliased");
    if (HAS_SLOT31) user_test(31, FAST, 10);
    if (HAS_REFERENCE) begin
      select_slot(0, REF_PLL ? FAST : DIRECT, REF_PLL ? 10 : 20);
      wait (dut.selection_valid === 1);
      repeat (40) @(negedge dut.design_clock[0]);
      if (dut.pll_enable !== REF_PLL || dut.design_reset[1] !== 1)
        $fatal(1, "reference sharing");
      $display("REFERENCE PASS period %0d ns", REF_PLL ? 10 : 20);
    end
    user_test(1, DIRECT, 20);
    if (HAS_SLOT7) user_test(7, FAST, 10);
    if (!HAS_SLOT7 && !HAS_REFERENCE) begin
      for (int sel = 0; sel < 2; ++sel)
        for (int n = sel ? 17 : 20; n <= (sel ? 24 : 48); ++n)
          for (int od = 0; od < 4; ++od)
            if (legal_tuple(n, sel, od))
              user_test(1, {2'b10, n[7:0], sel[0], od[1:0]},
                        40.0 * (1 << od) / (n * (sel + 1)));
      $display("MULTIPLIER SWEEP PASS 13 tuples across 7 frequencies");
      check_decode();
      uart_user();
    end
    $display("USER PLL PASS");
    $finish;
  end
  initial begin #5000000; $fatal(1, "timeout"); end
endmodule

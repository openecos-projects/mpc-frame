// Deliberately change every hardwired field during managed operation.
// Run the first takeover at the real package baud rate.
module FrameManagerTb;
  timeunit 1ns; timeprecision 1ps;
  parameter integer TICKS = 434;
  logic clock = 0, reset = 1, mgmt_en = 0;
  logic [4:0] slot_sel = 0;
  logic [3:0] pins = 0;
  tri [108:0] user_io;
  always #10 clock = !clock;
  `include "Host.svh"
  // Driving user pads during reset must not affect slot or clock selection.
  assign user_io[6:0] = 7'h7f;
  assign user_io[72:60] = 13'h1fff;
  FrameTop dut(.pll_en(pins[3]), .pll_cfg(pins[2:0]), .*);
  defparam dut.u_manager.uart.BIT_CYCLES = TICKS;

  task automatic check_slot(input logic [12:0] cfg, input time period);
    time stamp;
    if (dut.selection_valid !== 1 || dut.design_id !== 0 || dut.pll_config !== cfg ||
        dut.design_reset !== ~32'd1 || user_io[7] !== 1'b1)
      $fatal(1,"wrong slot %0d cfg %h live %b", dut.design_id, dut.pll_config, dut.selection_valid);
    @(posedge dut.design_clock[0]); stamp = $time;
    @(posedge dut.design_clock[0]);
    if ($time - stamp != period) $fatal(1,"wrong period %0d", $time-stamp);
    @(negedge clock);
  endtask

  // No asynchronous source transition may pass a live slot gate.
  always @(dut.use_board) begin
    if ($time > 0 && (clock !== 0 || dut.clock_enable !== 0 ||
        dut.design_reset !== '1 || dut.payload_oe !== 0))
      $fatal(1,"clock source switched outside the isolated low phase");
  end

  // Backpressure a real firmware store until after the watchdog reply.
  // The outstanding AXI transfer must retire without taking the slot.
  task automatic late_store(input logic do_apply);
    mgmt_en = 1;
    repeat (250) @(negedge clock);
    if (do_apply) command(32'h10088180,32'h88180);
    force dut.u_manager.awready = 0;
    force dut.u_manager.wready = 0;
    command(do_apply ? 32'h20000000 : 32'h60000000,32'h20000000);
    if (dut.u_manager.awvalid !== 1 || dut.u_manager.wvalid !== 1 ||
        dut.u_manager.awaddr !== (do_apply ? 32'h10000004 : 32'h1000001c) ||
        dut.u_manager.bus_fault !== 1 || dut.claimed !== 0)
      $fatal(1,"expected stalled store and watchdog reply");
    check_slot(0,20);
    release dut.u_manager.awready;
    release dut.u_manager.wready;
    repeat (400) @(negedge clock);
    if (dut.claimed !== 0 || dut.cpu_profile !== 0 || dut.u_manager.drain !== 0 ||
        dut.u_manager.staged !== do_apply || dut.u_manager.bus_fault !== 1)
      $fatal(1,"late store changed hardwired operation");
    check_slot(0,20);
    mgmt_en = 0;
    repeat (35) @(negedge clock);
    check_slot(0,20);
  endtask

  always @(negedge clock) begin
    if (!reset && dut.isolate && (dut.design_reset !== '1 || dut.payload_oe !== 0))
      $fatal(1,"slot not isolated");
    if (!reset && dut.design_clock[31:1] !== 0) $fatal(1,"empty slot clock");
  end

  initial begin
    repeat (24) @(negedge clock);
    reset = 0;
    repeat (8) @(negedge clock);
    check_slot(0,20);
    late_store(0);
    late_store(1);
    send_frame({8'ha5,32'h60000000,checksum(40'ha560000000)});
    if (mgmt_tx !== 1 || dut.cpu_reset !== 1) $fatal(1,"mask ignored");
    check_slot(0,20);
    mgmt_en = 1;
    repeat (250) @(negedge clock);
    slot_sel = 31; pins = 4'h8;
    // Truncation, bad stop bit and bad CRC must not write the mailbox.
    send_byte(8'ha5,1); send_byte(8'h10,1);
    repeat (TICKS*34) @(negedge clock);
    if (dut.u_manager.uart.count !== 0) $fatal(1,"partial frame timeout");
    send_byte(8'ha5,0);
    repeat (TICKS*2) @(negedge clock);
    send_frame({8'ha5,32'h60000000,~checksum(40'ha560000000)});
    if (dut.u_manager.pending !== 0 || dut.claimed !== 0) $fatal(1,"bad packet");
    command(32'h50000000,0);
    command(32'h1000001f,31);
    command(32'h20000000,32'h10000002);
    command(32'h10080000,32'h80000);
    command(32'h20000000,32'h10000002);
    // Valid VCO, unsupported output. A raw UART frame bypasses host checks.
    command(32'h10085380,32'h85380); // 20,1,3 -> 125 MHz
    command(32'h20000000,32'h10000002);
    command(32'h10089080,32'h89080); // 36,0,1 -> 450 MHz
    command(32'h20000000,32'h10000002);
    if (dut.claimed !== 0) $fatal(1,"off-grid request took ownership");
    check_slot(0,20);
    command(32'h10088180,32'h88180);
    check_slot(0,20);
    command(32'h20000000,32'h88180);
    repeat (1100) @(negedge clock);
    check_slot(13'h1103,10);
    pins = 0; slot_sel = 1;
    command(32'h100c0000,32'hc0000);
    command(32'h20000000,32'h10000002);
    check_slot(13'h1103,10);
    command(32'h60000000,0);
    if (dut.selection_valid !== 0 || user_io[7] !== 1'bz) $fatal(1,"STOP lost ownership");
    command(32'h20000000,32'hc0000);
    repeat (1100) @(negedge clock);
    check_slot(13'h1800,40);

    // Stall the CPU during a pending request. No firmware or UART response
    // is required to re-enter the hardwired path.
    force dut.u_manager.write = 0;
    command(32'h50000000,32'h20000000);
    if (dut.selection_valid !== 0 || dut.payload_oe !== 0) $fatal(1,"fault isolation");
    slot_sel = 0; pins = 0;
    mgmt_en = 0;
    repeat (35) @(negedge clock);
    check_slot(0,20);
    release dut.u_manager.write;
    mgmt_en = 1;
    repeat (250) @(negedge clock);
    command(32'h50000000,0);
    check_slot(0,20);
    command(32'h60000000,0);
    if (dut.selection_valid !== 0) $fatal(1,"hardwired STOP");
    command(32'h10000000,0);
    command(32'h20000000,0);
    check_slot(0,20);
    // A manual mask during a live run must override even stuck CPU outputs.
    force dut.claimed = 1;
    force dut.cpu_run = 1;
    pins = 4'h9; slot_sel = 0;
    mgmt_en = 0;
    repeat (6) @(negedge clock);
    if (dut.payload_oe !== 0 || dut.pll_enable) $fatal(1,"unsafe mask");
    repeat (1100) @(negedge clock);
    check_slot(13'h1103,10);
    // CKOUT1 never falls again. Reset and hardware override must not wait
    // for another edge of the failed clock, even when reusing this slot.
    @(posedge dut.design_clock[0]);
    #1 force dut.pll_source = 1;
    repeat (42) @(negedge clock);
    if (!dut.pll_failed || dut.design_reset !== '1 || dut.payload_oe !== 0)
      $fatal(1,"stuck-high clock did not isolate");
    pins = 0;
    mgmt_en = 1;
    repeat (5) @(negedge clock);
    mgmt_en = 0;
    repeat (35) @(negedge clock);
    check_slot(0,20);
    release dut.pll_source;
    release dut.claimed;
    release dut.cpu_run;
    slot_sel = 1;
    reset = 1;
    repeat (24) @(negedge clock);
    reset = 0;
    repeat (1100) @(negedge clock);
    if (dut.selection_valid !== 0 || dut.design_clock !== 0 || dut.payload_oe !== 0)
      $fatal(1,"unpopulated hardwired slot must stay isolated");
    $display("UART MANAGEMENT PASS %0d clocks/bit",TICKS);
    $finish;
  end
  initial begin #35000000; $fatal(1,"UART timeout"); end
endmodule

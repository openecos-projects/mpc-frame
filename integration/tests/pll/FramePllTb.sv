`timescale 1ns/1ps
module FramePllTb;
  logic board_clock = 0, request, stop = 0, power = 0, held_high = 0;
  wire refclk, en, gate, reset, slot_clock, raw, failed;
  wire vdd = power, vss = 0;
  wire monitored = stop ? held_high : raw;
  always #10 board_clock = !board_clock;
  PLL_TOP pll(.AVDD(vdd), .AVSS(vss), .DVDD(vdd), .DVSS(vss),
              .DVDD_DRV(vdd), .DVSS_DRV(vss), .REFCLK(refclk), .EN(en),
              .N(8'd32), .OD(2'b11), .BP(1'b0), .SELECT(1'b0),
              .CKOUT1(raw), .CKOUT2(), .CKTST());
  FramePllControl ctrl(board_clock, request, monitored, refclk, en, gate, failed);
  FrameClockGate icg(.clock(monitored), .enable(gate), .direct(1'b0),
                     .gated_clock(slot_clock), .slot_reset(reset));
  integer edges = 0;
  time prev_edge, prev_ref, enabled;
  time first_ref = 0;
  always @(negedge request) first_ref = 0;
  always @(posedge en) begin
    enabled = $time;
    if ($time - first_ref !== 100 || refclk !== 0)
      $fatal(1,"expected EN 100 ns after first REFCLK rising edge, got %0d ns", $time - first_ref);
  end
  always @(posedge refclk) begin
    if (first_ref == 0) first_ref = $time;
    else if ($time - prev_ref != 40) $fatal(1,"bad REFCLK");
    prev_ref = $time;
  end
  always @(posedge slot_clock) begin
    if (!request || $time-enabled < 20480) $fatal(1,"early clock");
    if (edges > 0 && $time-prev_edge != 10) $fatal(1,"bad CKOUT1");
    if (edges < 2 && reset !== 1) $fatal(1,"missing reset edge");
    edges++;
    prev_edge = $time;
  end
  task automatic restart;
    @(negedge board_clock); request = 0;
    #2; if (reset !== 1 || gate !== 0) $fatal(1,"isolation");
    repeat (20) @(negedge board_clock);
    if (en) $fatal(1,"EN still set");
    edges = 0;
    request = 1;
  endtask
  initial begin
    // Give the isolated gate a real assertion edge before clock startup.
    #1 request = 0;
    power = 1;
    repeat (20) @(negedge board_clock);
    request = 1;
    repeat (200) @(negedge board_clock);
    if (reset !== 1 || gate !== 0) $fatal(1,"released while starting");
    restart();
    wait (!reset);
    if (edges != 2) $fatal(1,"release at %d",edges);
    repeat (500) @(negedge slot_clock);
    stop = 1;
    repeat (40) @(negedge board_clock);
    if (reset !== 1 || gate !== 0) $fatal(1,"stalled clock");
    stop = 0;
    repeat (100) @(negedge board_clock);
    if (reset !== 1 || gate !== 0) $fatal(1,"unsafe recovery");
    restart();
    wait (!reset);
    // CKOUT1 can also stop high. Reset must assert without a falling edge.
    repeat (50) @(posedge slot_clock);
    #1 held_high = 1;
    stop = 1;
    repeat (40) @(negedge board_clock);
    if (reset !== 1 || gate !== 0 || slot_clock !== 1) $fatal(1,"stopped high");
    @(negedge raw);
    stop = 0;
    held_high = 0;
    repeat (40) @(negedge board_clock);
    if (reset !== 1 || gate !== 0 || slot_clock !== 0) $fatal(1,"high stall recovery");
    stop = 1;
    restart();
    repeat (1100) @(negedge board_clock);
    if (reset !== 1 || gate !== 0 || edges) $fatal(1,"missing clock at startup");
    $display("FRAME PLL PASS 25 MHz reference, 100 MHz slot, reset, stop and restart");
    $finish;
  end
  initial begin #100000; $fatal(1,"PLL test timed out"); end
endmodule

module ManagerCoreTb;
  timeunit 1ns; timeprecision 1ps;
  localparam int TICKS = 16;
  logic clock = 0, reset = 1;
  always #10 clock = !clock;
  `include "Host.svh"
  wire claim, request;
  wire [19:0] active;
  FrameManager dut (.clock(clock), .reset(reset), .uart_rx(mgmt_rx), .uart_tx(mgmt_tx),
    .claimed(claim), .present(32'h80000001), .selection_valid(1'b0), .pll_failed(1'b0),
    .active(active), .run_request(request));
  defparam dut.uart.BIT_CYCLES = TICKS;
  // Release the write channels so the ACK reaches the CSR either one
  // cycle before timeout or on the exact cycle the watchdog fires.
  task automatic ack_boundary(input logic collide);
    reset = 1;
    repeat (20) @(negedge clock);
    reset = 0;
    repeat (200) @(negedge clock);
    force dut.awready = 0;
    force dut.wready = 0;
    fork
      command(32'h50000000, collide ? 32'h20000000 : 0);
      begin
        while (dut.service_time != (collide ? 4094 : 4093)) @(negedge clock);
        if (dut.awvalid !== 1 || dut.awaddr !== 32'h10000014 || dut.wvalid !== 1)
          $fatal(1,"missing ACK store");
        release dut.awready;
        release dut.wready;
        @(negedge clock);
        if (dut.write_pair !== 1 || dut.service_time !== (collide ? 4095 : 4094))
          $fatal(1,"misaligned ACK");
        @(negedge clock);
        if (dut.bvalid !== 1 || dut.bbad !== collide) $fatal(1,"AXI completion");
      end
    join
    if (dut.bus_fault !== collide || dut.pending !== 0 || claim !== 0)
      $fatal(1,"watchdog priority");
    command(32'h50000000, collide ? 32'h20000000 : 0);
  endtask

  initial begin
    ack_boundary(0);
    ack_boundary(1);
    reset = 1;
    force dut.instruction = 32'h0000006f;
    repeat (20) @(negedge clock);
    reset = 0;
    repeat (200) @(negedge clock);
    command(32'h10088180,32'h40000000);
    command(32'h20000000,32'h40000000);
    if (claim !== 0 || request !== 0 || active !== 0 || dut.staged !== 0)
      $fatal(1,"inert CPU allowed configuration");
    reset = 1;
    release dut.instruction;
    repeat (20) @(negedge clock);
    reset = 0;
    repeat (200) @(negedge clock);
    command(32'h10088180,32'h88180);
    if (claim !== 0) $fatal(1,"STAGE took ownership");
    command(32'h20000000,32'h88180);
    command(32'h50000000,144);
    if (claim !== 1 || request !== 1 || active !== 20'h88180) $fatal(1,"APPLY");
    command(32'h60000000,0);
    if (request !== 0 || active !== 20'h88180) $fatal(1,"STOP");
    command(32'h12345678,32'h10000001);
    command(32'h20000001,32'h10000001);
    command(32'h10088180,32'h88180);
    command(32'h20000000,32'h88180);
    // A reserved bit must not alias a populated slot or overwrite SHADOW.
    command(32'h60000000,0);
    command(32'h1000001f,31);
    command(32'h10000020,32'h10000001);
    command(32'h10000040,32'h10000001);
    command(32'h40000000,31);
    command(32'h20000000,31);
    if (active !== 31 || request !== 1) $fatal(1,"slot 31 not active");
    // A bad transfer must stick even after the bus returns to idle.
    wait (dut.arready === 1);
    @(negedge clock);
    force dut.arvalid = 1;
    force dut.araddr = 32'hdeadbeef;
    repeat (12) @(negedge clock);
    release dut.arvalid;
    release dut.araddr;
    if (dut.bus_fault !== 1 || request !== 0 || claim !== 1)
      $fatal(1,"illegal bus access did not isolate CPU");
    command(32'h50000000,32'h20000000);
    $display("MANAGEMENT CORE AND INERT ROM PASS");
    $finish;
  end
  initial begin #1200000; $fatal(1,"timeout"); end
endmodule

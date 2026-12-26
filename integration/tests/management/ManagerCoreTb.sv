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

  // Drive the read channel independently of the CPU. Each accepted beat
  // must be visible immediately after its rising edge and stable on stalls.
  task automatic rom_reads;
    logic [31:0] expected [0:3];
    expected[0] = 32'h100000b7;
    expected[1] = 32'h00100113;
    expected[2] = 32'h0020ac23;
    expected[3] = 32'h00c0a183;
    force dut.arvalid = 0;
    force dut.araddr = 32'h30000000;
    force dut.arlen = 3;
    force dut.arburst = 1;
    force dut.arsize = 2;
    force dut.arid = 9;
    force dut.rready = 0;
    force dut.awvalid = 0;
    force dut.wvalid = 0;
    repeat (4) @(negedge clock);
    if (dut.u_rom.CEB !== 1 || dut.rvalid !== 0) $fatal(1,"ROM during reset");
    reset = 0;
    @(negedge clock);
    if (dut.arready !== 1) $fatal(1,"ROM unavailable after reset");
    force dut.arvalid = 1;
    @(negedge clock);
    force dut.arvalid = 0;
    force dut.araddr = 32'h300003fc;
    for (int i = 0; i < 4; ++i) begin
      if (dut.rvalid !== 1 || dut.rid !== 9 || dut.rbad !== 0 ||
          dut.rlast !== (i == 3) || dut.rdata !== expected[i])
        $fatal(1,"ROM burst beat %0d got %h", i, dut.rdata);
      if (i == 1 || i == 3) begin
        force dut.rready = 0;
        repeat (3) begin
          @(negedge clock);
          if (dut.rvalid !== 1 || dut.rlast !== (i == 3) || dut.rdata !== expected[i] ||
              dut.u_rom.CEB !== 1 || dut.arready !== 0) $fatal(1,"ROM changed on stall");
        end
      end
      force dut.rready = 1;
      @(negedge clock);
    end
    if (dut.rvalid !== 0 || dut.arready !== 1) $fatal(1,"burst did not complete");
    force dut.arlen = 0;
    force dut.arvalid = 1;
    force dut.rready = 0;
    @(negedge clock);
    if (dut.rvalid !== 1 || dut.rlast !== 1 || dut.rdata !== 32'h13)
      $fatal(1,"last ROM word");
    reset = 1;
    @(negedge clock);
    if (dut.rvalid !== 0 || dut.u_rom.CEB !== 1) $fatal(1,"stalled response survived reset");
    release dut.arvalid;
    release dut.araddr;
    release dut.arlen;
    release dut.arburst;
    release dut.arsize;
    release dut.arid;
    release dut.rready;
    release dut.awvalid;
    release dut.wvalid;
    $display("ROM AXI PASS first, INCR, stalls, final word and reset");
  endtask

  initial begin
    rom_reads();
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

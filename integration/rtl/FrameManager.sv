// Private NPC, instruction ROM and AXI target on the ungated board clock.
module FrameManager (
    input wire clock, reset,
    input wire uart_rx,
    output wire uart_tx,
    output logic claimed,
    input wire [31:0] present,
    input wire selection_valid, pll_failed,
    output logic [19:0] active,
    output wire run_request
);
  wire [31:0] awaddr, wdata, araddr, rdata;
  wire [3:0] awid, arid, wstrb;
  wire [7:0] awlen, arlen;
  wire [2:0] awsize, arsize;
  wire [1:0] awburst, arburst;
  wire awvalid, wvalid, wlast, arvalid, rready, bready;
  logic [3:0] rid, bid;
  logic rvalid, bvalid, rbad, bbad;
  logic [7:0] beats, index;
  logic [31:0] saved_addr, saved_data, read_value;
  logic have_addr, have_data, bad_addr, bad_data, from_rom;
  logic accept_reads;
  wire arready = accept_reads && !rvalid;
  wire awready = !have_addr && !bvalid;
  wire wready = !have_data && !bvalid;
  wire rlast = beats == 0;
  wire [31:0] instruction;
  assign rdata = from_rom ? instruction : read_value;

  // NPC's external slave interface is unused in this private memory map.
  wire unused_aw, unused_w, unused_b, unused_ar, unused_r, unused_last;
  wire [1:0] unused_bresp, unused_rresp;
  wire [3:0] unused_bid, unused_rid;
  wire [31:0] unused_data;
  FrameMgmt_NPC cpu (
    .clock(clock), .reset(reset), .io_interrupt(1'b0),
    .io_master_awready(awready), .io_master_awvalid(awvalid), .io_master_awaddr(awaddr),
    .io_master_awsize(awsize), .io_master_awid(awid), .io_master_awlen(awlen),
    .io_master_awburst(awburst), .io_master_wready(wready), .io_master_wvalid(wvalid),
    .io_master_wdata(wdata), .io_master_wstrb(wstrb), .io_master_wlast(wlast),
    .io_master_bready(bready), .io_master_bvalid(bvalid), .io_master_bresp({bbad,1'b0}),
    .io_master_bid(bid), .io_master_arready(arready), .io_master_arvalid(arvalid),
    .io_master_araddr(araddr), .io_master_arsize(arsize), .io_master_arid(arid),
    .io_master_arlen(arlen), .io_master_arburst(arburst), .io_master_rready(rready),
    .io_master_rvalid(rvalid), .io_master_rresp({rbad,1'b0}), .io_master_rdata(rdata),
    .io_master_rlast(rlast), .io_master_rid(rid),
    .io_slave_awready(unused_aw), .io_slave_awvalid(1'b0), .io_slave_awaddr(32'b0),
    .io_slave_awsize(3'b0), .io_slave_awid(4'b0), .io_slave_awlen(8'b0), .io_slave_awburst(2'b0),
    .io_slave_wready(unused_w), .io_slave_wvalid(1'b0), .io_slave_wdata(32'b0),
    .io_slave_wstrb(4'b0), .io_slave_wlast(1'b0), .io_slave_bready(1'b0),
    .io_slave_bvalid(unused_b), .io_slave_bresp(unused_bresp), .io_slave_bid(unused_bid),
    .io_slave_arready(unused_ar), .io_slave_arvalid(1'b0), .io_slave_araddr(32'b0),
    .io_slave_arsize(3'b0), .io_slave_arid(4'b0), .io_slave_arlen(8'b0),
    .io_slave_arburst(2'b0), .io_slave_rready(1'b0), .io_slave_rvalid(unused_r),
    .io_slave_rresp(unused_rresp), .io_slave_rdata(unused_data),
    .io_slave_rlast(unused_last), .io_slave_rid(unused_rid)
  );

  logic [19:0] shadow;
  logic staged, rejected, enabled, booted, pending, bus_fault;
  logic [31:0] request;
  logic [11:0] service_time;
  logic [4:0] drain;
  logic [2:0] arm;
  (* ASYNC_REG = "TRUE" *) logic [1:0] running;
  wire direct, bypass, multiply;
  FramePllDecode check_profile (.profile(shadow[19:7]), .direct(direct),
    .bypass(bypass), .multiply(multiply));
  wire allowed = staged && !enabled && drain == 0 && shadow[6:5] == 0 &&
                 present[shadow[4:0]] &&
                 (direct || bypass || multiply);
  wire [31:0] status = {24'd0, claimed, |drain, pll_failed, enabled, staged,
                        running[1], rejected, pending};
  assign run_request = arm[2] && enabled && !bus_fault;

  // Allow the selector and source to settle while isolated. Keep the old
  // profile frozen through STOP until the gate and PLL have shut down.
  always_ff @(posedge clock or posedge reset) begin
    if (reset) begin
      arm <= 0; running <= 0; service_time <= 0;
    end else begin
      running <= {running[0], selection_valid && enabled};
      arm <= {arm[1:0], enabled};
      if (!pending) service_time <= 0;
      else if (!(&service_time)) service_time <= service_time + 1'b1;
    end
  end

  // One outstanding read. Cache line fills are aligned, four-beat INCR reads.
  localparam logic [31:0] BASE = 32'h10000000;
  wire read_rom = araddr[31:10] == 22'h0c0000;
  wire read_csr = araddr == BASE || araddr == BASE+8 || araddr == BASE+12 || araddr == BASE+16;
  wire read_ok = arsize == 2 && araddr[1:0] == 0 &&
                 ((arlen == 0 && (read_rom || read_csr)) ||
                  (read_rom && araddr[3:0] == 0 && arlen == 3 && arburst == 1));
  // Qualify the synchronous chip select with a registered reset release.
  always_ff @(posedge clock or posedge reset) begin
    if (reset) accept_reads <= 0;
    else accept_reads <= 1;
  end

  // The macro captures A on the same edge as the AR handshake. During an
  // INCR burst, advance only as the CPU consumes each non-final beat. CEB
  // holds Q on backpressure, during CSR reads and when the manager is reset.
  wire rom_first = arvalid && arready && read_rom && read_ok;
  wire rom_next = from_rom && rvalid && rready && !rlast;
  wire [7:0] rom_addr = rom_first ? araddr[9:2] : index + 8'd1;
  ics55_ecos_rom_256x32_m8_b1 u_rom (
    .CLK(clock), .CEB(!(rom_first || rom_next)), .A(rom_addr),
    .MARE(1'b0), .MAR(4'b0), .Q(instruction)
  );

  always_ff @(posedge clock or posedge reset) begin
    if (reset) begin
      rvalid <= 0; rbad <= 0; rid <= 0; index <= 0; beats <= 0;
      from_rom <= 0; read_value <= 0;
    end else if (arvalid && arready) begin
      rvalid <= 1; rid <= arid; rbad <= !read_ok;
      from_rom <= read_rom && read_ok;
      index <= araddr[9:2]; beats <= arlen;
      case (araddr)
        BASE:    read_value <= {12'd0, shadow};
        BASE+8:  read_value <= {12'd0, active};
        BASE+12: read_value <= status;
        BASE+16: read_value <= request;
        default: read_value <= 0;
      endcase
    end else if (rvalid && rready) begin
      if (rlast) rvalid <= 0;
      else begin
        index <= index + 1'b1;
        beats <= beats - 1'b1;
      end
    end
  end

  // Accept the write address and data independently. Only full-word stores
  // to the five writable registers have side effects.
  wire write_pair = have_addr && have_data;
  wire write_ok = !bad_addr && !bad_data;
  // Complete AXI even on a fault, but never commit a late store. The
  // watchdog wins a tie with an ACK. A completed request may leave a
  // saturated counter for one cycle, so only time out a pending command.
  wire fault = bus_fault || (pending && &service_time) ||
               (arvalid && arready && !read_ok) || (write_pair && !write_ok);
  wire write = write_pair && !fault;
  always_ff @(posedge clock or posedge reset) begin
    if (reset) begin
      have_addr <= 0; have_data <= 0; bad_addr <= 0; bad_data <= 0;
      saved_addr <= 0; saved_data <= 0; bid <= 0; bvalid <= 0; bbad <= 0;
      bus_fault <= 0;
    end else begin
      bus_fault <= fault;
      if (awvalid && awready) begin
        have_addr <= 1; bid <= awid; saved_addr <= awaddr;
        bad_addr <= awlen != 0 || awsize != 2 || awburst > 1 ||
                    !(awaddr == BASE || awaddr == BASE+4 || awaddr == BASE+20 || awaddr == BASE+24 ||
                      awaddr == BASE+28);
      end
      if (wvalid && wready) begin
        have_data <= 1; saved_data <= wdata;
        bad_data <= !wlast || wstrb != 4'hf;
      end
      if (write_pair) begin
        have_addr <= 0; have_data <= 0;
        bvalid <= 1; bbad <= fault;
      end else if (bvalid && bready) bvalid <= 0;
    end
  end

  // A write to SHADOW never disturbs an active profile.
  wire stop = write && saved_addr == BASE+28 && saved_data == 1;
  always_ff @(posedge clock or posedge reset) begin
    if (reset) drain <= 0;
    else if (stop) drain <= 20;
    else if (drain != 0) drain <= drain - 1'b1;
  end
  wire apply = write && saved_addr == BASE+4 && saved_data == 1;
  always_ff @(posedge clock or posedge reset) begin
    if (reset) begin
      shadow <= 0; active <= 0; staged <= 0;
      enabled <= 0; rejected <= 0; booted <= 0; claimed <= 0;
    end else if (write) begin
      if (saved_addr == BASE) begin
        shadow <= saved_data[19:0]; staged <= 1; rejected <= 0;
      end
      if (stop) begin
        enabled <= 0; rejected <= 0; claimed <= 1;
      end
      if (apply) begin
        rejected <= !allowed;
        if (allowed) begin
          active <= shadow; enabled <= 1; staged <= 0; claimed <= 1;
        end
      end
      if (saved_addr == BASE+24) booted <= saved_data[0];
    end
  end

  // Only firmware can acknowledge a command. Neither the UART nor its
  // error path can write the live clock or selection registers.
  wire [31:0] command;
  wire valid, busy;
  wire accept = valid && !pending && !busy;
  wire ack = pending && write && saved_addr == BASE+20;
  wire respond = (ack || (pending && bus_fault) || (accept && (!booted || bus_fault)));
  wire [31:0] response = bus_fault ? 32'h20000000 :
                         !booted ? 32'h40000000 : saved_data;
  FrameUart uart (.clock(clock), .reset(reset), .rx(uart_rx), .tx(uart_tx),
    .valid(valid), .word(command), .respond(respond), .response(response), .busy(busy));
  always_ff @(posedge clock or posedge reset) begin
    if (reset) begin
      request <= 0; pending <= 0;
    end else if (bus_fault || ack) pending <= 0;
    else if (accept && booted) begin
      request <= command; pending <= 1;
    end
  end
endmodule

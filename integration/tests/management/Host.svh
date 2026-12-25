  logic mgmt_rx = 1;
  wire mgmt_tx;
  function automatic [7:0] checksum(input logic [39:0] bits);
    logic [7:0] remainder;
    remainder = 0;
    for (integer i=39; i>=0; i--)
      remainder = ((remainder<<1) ^ ((bits[i]^remainder[7]) ? 8'h07 : 8'h00));
    return remainder;
  endfunction

  task automatic send_byte(input logic [7:0] data, input logic good_stop);
    mgmt_rx = 0; repeat (TICKS) @(negedge clock);
    for (integer i=0; i<8; i++) begin
      mgmt_rx = data[i]; repeat (TICKS) @(negedge clock);
    end
    mgmt_rx = good_stop; repeat (TICKS) @(negedge clock);
    mgmt_rx = 1;
  endtask

  task automatic send_frame(input logic [47:0] packet);
    for (integer j=5; j>=0; j--) send_byte(packet[j*8+:8],1);
  endtask

  task automatic receive_frame(output logic [47:0] packet);
    for (integer j=5; j>=0; j--) begin
      wait (mgmt_tx === 0);
      repeat (TICKS + TICKS/2) @(negedge clock);
      for (int i=0; i<8; i++) begin
        packet[j*8+i] = mgmt_tx;
        repeat (TICKS) @(negedge clock);
      end
      if (mgmt_tx !== 1) $fatal(1,"bad UART stop");
    end
    repeat (TICKS) @(negedge clock);
    if (packet[47:40] !== 8'h5a || packet[7:0] !== checksum(packet[47:8]))
      $fatal(1,"bad UART reply %h",packet);
  endtask

  task automatic command(input logic [31:0] value, expected);
    logic [47:0] response;
    fork
      send_frame({8'ha5,value,checksum({8'ha5,value})});
      receive_frame(response);
    join
    if (response[39:8] !== expected)
      $fatal(1,"command %h returned %h expected %h",value,response,expected);
  endtask

// 50 MHz board clock, 115200 8N1. Each frame is a header, a big-endian
// 32-bit word and CRC-8 (poly 0x07, init 0) of the first five bytes.
module FrameUart #(
  parameter integer BIT_CYCLES = 434
) (
  input wire clock, reset, rx,
  output wire tx,
  output logic valid,
  output logic [31:0] word,
  input wire respond,
  input wire [31:0] response,
  output logic busy
);
  localparam integer W = $clog2(BIT_CYCLES);
  localparam logic [W-1:0] LAST = W'(BIT_CYCLES-1);
  // Reception completes at the stop-bit sample. Count the rest of the
  // stop bit before the 32 full idle bits, including for odd dividers.
  localparam integer GAP_LIMIT = 33*BIT_CYCLES - BIT_CYCLES/2;
  localparam integer TW = $clog2(GAP_LIMIT);
  function automatic [7:0] crc8(input logic [7:0] seed, data);
    logic [7:0] v;
    v = seed ^ data;
    for (int i = 0; i < 8; i++)
      v = {v[6:0],1'b0} ^ (v[7] ? 8'h07 : 8'd0);
    return v;
  endfunction

  (* ASYNC_REG = "TRUE" *) logic [1:0] rx_sync;
  logic [W-1:0] rx_timer;
  logic [3:0] rx_bit;
  logic [7:0] data, rx_crc;
  logic [2:0] count;
  logic [TW-1:0] gap;
  logic [31:0] buffer_word;
  logic prev;
  always_ff @(posedge clock or posedge reset) begin
    if (reset) begin
      rx_sync <= '1; prev <= 1; rx_timer <= 0; rx_bit <= 0; data <= 0;
      count <= 0; gap <= 0; rx_crc <= 0; valid <= 0; word <= 0; buffer_word <= 0;
    end else begin
      rx_sync <= {rx_sync[0],rx};
      prev <= rx_sync[1];
      valid <= 0;
      if (rx_bit == 0) begin
        if (count != 0) begin
          if (gap == TW'(GAP_LIMIT-1)) count <= 0;
          else gap <= gap + 1'b1;
        end
        if (prev && !rx_sync[1]) begin
          rx_bit <= 1;
          rx_timer <= W'(BIT_CYCLES/2-1);
        end
      end else if (rx_timer != 0) rx_timer <= rx_timer - 1'b1;
      else begin
        rx_timer <= LAST;
        if (rx_bit == 1) begin
          // Reject a false start at the centre of the start bit.
          if (rx_sync[1]) begin rx_bit <= 0; count <= 0; end
          else rx_bit <= 2;
        end else if (rx_bit < 10) begin
          data <= {rx_sync[1],data[7:1]};
          rx_bit <= rx_bit + 1'b1;
        end else begin
          rx_bit <= 0; gap <= 0;
          if (!rx_sync[1] || busy) count <= 0;
          else if (count == 0) begin
            if (data == 8'ha5) begin count <= 1; rx_crc <= crc8(0,data); end
          end else if (count < 5) begin
            buffer_word <= {buffer_word[23:0],data};
            rx_crc <= crc8(rx_crc,data);
            count <= count + 1'b1;
          end else begin
            count <= 0;
            if (data == rx_crc) begin valid <= 1; word <= buffer_word; end
          end
        end
      end
    end
  end

  logic [W-1:0] tx_timer;
  logic [3:0] tx_bit;
  logic [2:0] tx_byte;
  logic [9:0] shift;
  logic [31:0] body;
  logic [7:0] tx_crc;
  assign tx = busy ? shift[0] : 1'b1;
  always_ff @(posedge clock or posedge reset) begin
    if (reset) begin
      busy <= 0; tx_timer <= 0; tx_bit <= 0; tx_byte <= 0;
      shift <= '1; body <= 0; tx_crc <= 0;
    end else if (!busy) begin
      if (respond) begin
        busy <= 1; tx_timer <= LAST; tx_bit <= 0; tx_byte <= 0;
        shift <= {1'b1,8'h5a,1'b0}; body <= response; tx_crc <= crc8(0,8'h5a);
      end
    end else if (tx_timer != 0) tx_timer <= tx_timer - 1'b1;
    else begin
      tx_timer <= LAST;
      if (tx_bit != 9) begin
        shift <= {1'b1,shift[9:1]};
        tx_bit <= tx_bit + 1'b1;
      end else begin
        tx_bit <= 0;
        tx_byte <= tx_byte + 1'b1;
        if (tx_byte == 5) busy <= 0;
        else if (tx_byte == 4) shift <= {1'b1,tx_crc,1'b0};
        else begin
          shift <= {1'b1,body[31:24],1'b0};
          tx_crc <= crc8(tx_crc,body[31:24]);
          body <= {body[23:0],8'd0};
        end
      end
    end
  end
endmodule

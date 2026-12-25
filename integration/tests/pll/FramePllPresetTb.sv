// Check raw board encodings independently of the programmed integer table.
module FramePllPresetTb;
  timeunit 1ns; timeprecision 1ps;
  logic [3:0] pins;
  wire [12:0] profile;
  wire direct, bypass, multiply;
  FramePllPreset preset(.enable(pins[3]), .cfg(pins[2:0]), .profile(profile));
  FramePllDecode decode(.*);
  task automatic check(input logic [3:0] value, input logic [2:0] mode);
    pins = value;
    #1;
    if ({direct, bypass, multiply} !== mode)
      $fatal(1, "wrong mode for %b, profile=%h", pins, profile);
    if (multiply && (25 * profile[10:3] * (1 + profile[2]) !=
                     (50 * (1 + pins[2:0]) << profile[1:0])))
      $fatal(1, "wrong preset frequency for %b, profile=%h", pins, profile);
  endtask
  initial begin
    for (int i = 0; i < 16; i++)
      check(i[3:0], i < 8 ? 3'b100 : i == 8 ? 3'b010 : 3'b001);
    check(4'b0xxx, 3'b100);
    check(4'b0zzz, 3'b100);
    check(4'bx000, 0);
    check(4'bz111, 0);
    check(4'b1x01, 0);
    check(4'b101z, 0);
    $display("PLL PRESETS PASS 16 board words and unknown inputs");
    $finish;
  end
endmodule

// Board-clock arbitration. The mask, interlock and pin path are independent
// of firmware, UART traffic, and the state of the selected slot's clock.
module FrameConfigControl (
  input wire clock, reset, mgmt_en, claimed, cpu_run,
  input wire [17:0] pins,
  input wire [19:0] cpu_profile,
  output wire cpu_reset, isolate,
  output wire [4:0] slot,
  output logic [12:0] pll
);
  (* ASYNC_REG = "TRUE" *) logic en_meta, enabled;
  always_ff @(posedge clock) begin
    en_meta <= mgmt_en;
    enabled <= en_meta;
  end
  assign cpu_reset = reset || !enabled;
  wire owned = enabled && claimed;
  wire run = !owned || cpu_run;
  logic was_owned, was_running, was_enabled, hold;
  logic [4:0] guard;
  always_ff @(posedge clock) begin
    if (reset) begin
      was_owned <= 0;
      was_running <= 1;
      was_enabled <= 0;
      guard <= 0; hold <= 0;
    end else begin
      was_owned <= owned;
      was_running <= run;
      was_enabled <= enabled;
      // STOP can claim control without a preceding APPLY. A falling mask
      // always schedules a fresh pin sample, even if the CPU never booted.
      if (owned != was_owned || run != was_running || (was_enabled && !enabled)) begin
        guard <= 24;
        hold <= 1;
      end else if (guard != 0) begin
        guard <= guard - 1'b1;
        if (guard == 1) hold <= !run;
      end
    end
  end
  assign isolate = reset || hold;
  // Leave the old PLL programming untouched for twenty isolated board
  // cycles. Sample the new word before releasing any slot clock. External
  // reset provides the same isolation and requires stable pins at release.
  // UART bits 6:5 are reserved. They have no corresponding board pads.
  wire [17:0] target = (!reset && was_owned) ? {cpu_profile[19:7], cpu_profile[4:0]} : pins;
  assign slot = target[4:0];
  (* ASYNC_REG = "TRUE" *) logic [12:0] pll_meta;
  always_ff @(posedge clock) begin
    if (reset || (guard != 0 && guard <= 4)) begin
      pll_meta <= target[17:5];
      pll <= pll_meta;
    end
  end
endmodule

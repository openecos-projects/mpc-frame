// Fixed 50 MHz board clock. Only slot zero may request the 100 MHz source.
// PLL_TOP has no lock pin. Qualify startup time and monitor output activity.
module FramePllControl (
  input  wire  board_clock,
  input  wire  request,
  input  wire  pll_clock,
  output logic reference_clock,
  output wire  pll_enable,
  output wire  gate_enable,
  output wire  slot_reset
);
  // Supply two full 25 MHz periods before EN. Keep the divider running
  // throughout acquisition, independent of the gated SoC clock.
  logic [3:0] prime;
  logic [10:0] startup;
  always_ff @(posedge board_clock) begin
    if (!request) begin
      reference_clock <= 1'b0;
      prime <= '0;
      startup <= '0;
    end else begin
      reference_clock <= ~reference_clock;
      prime <= {prime[2:0], 1'b1};
      if (pll_enable && !startup[10]) startup <= startup + 1'b1;
    end
  end
  assign pll_enable = prime[3];

  // 1024 board cycles = 20.48 us, above 15 us typical. This is a guard
  // interval, not a guaranteed maximum acquisition time.
  wire qualified = request && startup[10];
  (* ASYNC_REG = "TRUE" *) logic [1:0] start_sync;
  always_ff @(posedge pll_clock or negedge qualified)
    if (!qualified) start_sync <= '0;
    else start_sync <= {start_sync[0], 1'b1};

  // Cross one level (100 MHz / 16) back to the always-running domain.
  // Clear on a live edge so the synchronizer drives data, not async reset.
  logic [3:0] heartbeat;
  always_ff @(posedge pll_clock)
    if (!start_sync[1]) heartbeat <= '0;
    else heartbeat <= heartbeat + 1'b1;

  (* ASYNC_REG = "TRUE" *) logic [1:0] feedback;
  logic previous, active, failed;
  logic [4:0] quiet;
  always_ff @(posedge board_clock) begin
    feedback <= {feedback[0], heartbeat[3]};
    previous <= feedback[1];
    if (!qualified) begin
      active <= 1'b0;
      failed <= 1'b0;
      quiet <= '0;
    end else if (feedback[1] != previous) begin
      active <= 1'b1;
      quiet <= '0;
    end else if (&quiet) begin
      failed <= 1'b1;
    end else quiet <= quiet + 1'b1;
  end

  // Asynchronous isolation still works if CKOUT1 stops. Release the gate
  // synchronously, then count actual clock edges delivered to the slot.
  wire run = qualified && active && !failed;
  (* ASYNC_REG = "TRUE" *) logic [3:0] release_pipe;
  always_ff @(posedge pll_clock or negedge run)
    if (!run) release_pipe <= '0;
    else release_pipe <= {release_pipe[2:0], 1'b1};
  assign gate_enable = run && release_pipe[1];
  // Both reset edges must have arrived. Only local flops release reset.
  assign slot_reset = ~&release_pipe[3:2];
endmodule

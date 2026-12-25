// Fixed 50 MHz board clock. All slots share one programmable PLL.
// PLL_TOP has no lock pin. Qualify startup time and monitor output activity.
module FramePllControl (
  input  wire  board_clock,
  input  wire  request,
  input  wire  pll_clock,
  output logic reference_clock,
  output wire  pll_enable,
  output wire  gate_enable,
  output wire  slot_reset,
  output logic failed
);
  // Start REFCLK on board edge 1. Two periods complete on edge 5.
  // Assert EN on edge 6 (REFCLK falling), clear of the reference rising edge.
  logic [5:0] prime;
  logic [10:0] startup;
  always_ff @(posedge board_clock) begin
    if (!request) begin
      reference_clock <= 1'b0;
      prime <= '0;
      startup <= '0;
    end else begin
      reference_clock <= ~reference_clock;
      prime <= {prime[4:0], 1'b1};
      if (pll_enable && !startup[10]) startup <= startup + 1'b1;
    end
  end
  assign pll_enable = prime[5];

  // 1024 board cycles = 20.48 us, above 15 us typical. This is a guard
  // interval, not a guaranteed maximum acquisition time.
  wire qualified = request && startup[10];
  (* ASYNC_REG = "TRUE" *) logic [1:0] start_sync;
  always_ff @(posedge pll_clock or negedge qualified)
    if (!qualified) start_sync <= '0;
    else start_sync <= {start_sync[0], 1'b1};

  // Hold each challenge until its echo arrives. Sampling a free-running
  // counter can alias at high integer multiples of the board clock.
  logic challenge;
  (* ASYNC_REG = "TRUE" *) logic [1:0] echo_sync, feedback;
  always_ff @(posedge pll_clock or negedge qualified)
    if (!qualified) echo_sync <= '0;
    else if (start_sync[1]) echo_sync <= {echo_sync[0], challenge};

  logic active;
  logic [4:0] quiet;
  always_ff @(posedge board_clock) begin
    feedback <= {feedback[0], echo_sync[1]};
    if (!qualified) begin
      challenge <= 1'b1;
      active <= 1'b0;
      failed <= 1'b0;
      quiet <= '0;
    end else if (feedback[1] == challenge) begin
      challenge <= ~challenge;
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

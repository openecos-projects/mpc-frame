# Design Selection, Clock, and Reset Control

[中文说明](../cn/design-control.md)

The sequence below describes the board clock path. Selection stays in the board domain. Any slot using the [shared PLL](pll.md) also waits for startup and output activity.

This document defines the synthesizable control contract for `FrameTop`.

## External contract

- `reset` is active high and must be asserted and released synchronously to `clock`.
- Each reset assertion starts a new design selection cycle.
- `reset` must remain asserted for at least 20 rising clock edges.
- Wait for chip outputs to release before driving the slot on `user_io[6:0]` and [clock straps](pll.md) on `user_io[72:60]`. Hold all 20 bits stable across at least the last two rising edges in reset. Relinquish both groups at reset deassertion. See [IO handoff](io-map.md).
- The slot and clock settings remain frozen during operation. The active design owns all of `user_io[72:0]`.

## Selection sequence

While reset is asserted, the two-stage synchronizer continuously samples
`user_io[6:0]`. All design clocks are disabled, every design reset is asserted,
and payload output enables are forced low.

After external reset is released:

1. The synchronized design ID is decoded to a one-hot selection.
2. The selected clock gate is enabled only while the source clock is low.
3. The selected design receives at least two complete clock edges while its
   internal reset remains asserted.
4. `selection_valid` becomes active, the selected reset is released, and its IO
   output enables may reach the payload pads.

Internal reset release is launched by the source rising edge through the
counter and combinational decode. Falling-edge release is not guaranteed.
The backend must time the actual counter/decode path to the macro reset pins
against the clock through the ICG, including recovery/removal checks. A testbench
changing external reset on a falling edge does not define this internal timing.

Unselected designs keep their clocks disabled and resets asserted. Reasserting
external reset returns all payload pads to high impedance and permits a new
design ID to be sampled.

## Clock gate mapping

`integration/rtl/FrameClockGate.sv` is the technology-independent behavior used by lint and
simulation. It latches the enable only during the source clock low phase, so an
enable transition cannot create a shortened high pulse. With FRAME_CX55 enabled,
the CX55 handoff directly instantiates the CKGTX1_9TSVT process clock gate.
Only occupied slots instantiate clock gates. Empty slots have their clocks tied
low and add no ICG load to the source clock.

## Verification

The maintainer repository's dedicated control regression covers designs 0, 1,
and 127, runtime selector isolation,
reselection after reset, one-hot selection, reset containment, rising-edge
release after sufficient reset clock edges, IO isolation,
unselected clock shutdown, and gated-clock pulse width.

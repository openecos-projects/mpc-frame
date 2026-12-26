# Design Selection, Clock, and Reset Control

[中文说明](../cn/design-control.md)

The sequence below describes the board clock path. Selection stays in the board domain. Any slot using the [shared PLL](pll.md) also waits for startup and output activity.

This document defines the synthesizable control contract for `FrameTop`.

## External contract

- `reset` is active high and must be asserted and released synchronously to `clock`.
- Each reset assertion starts a new design selection cycle.
- `reset` must remain asserted for at least 20 rising clock edges.
- Keep `slot_sel[4:0]` and the [4 dedicated PLL inputs](pll.md) stable across at least the last two rising edges in reset. All [109 user pads](io-map.md) are independent of configuration.
- Hardwired settings freeze during operation. [Management](control-plane.md) takeover, STOP and masking isolate the slots and allow 24 board clocks before the next run or stop state.

## Selection sequence

While reset is asserted, the two-stage synchronizer continuously samples
`slot_sel[4:0]`. All design clocks are disabled, every design reset is asserted,
and payload output enables are forced low.

After external reset is released:

1. The synchronized design ID is decoded to a one-hot selection.
2. The selected clock gate is enabled only while the source clock is low.
3. The [slot gate](../../rtl/FrameClockGate.sv) advances reset release on rising edges of its gated output. Direct mode requires three edges. BP and multiplied modes require two after PLL qualification. Board clock activity cannot advance release while the slot clock is stopped.
4. Once the last two stages are ready, the selected slot leaves reset. `selection_valid` allows its output enables to reach the pads.

[FrameTop](../../rtl/FrameTop.sv) updates the source select on the falling board edge. A gate can open only when the selection matches the profile and the source is ready. Disabling a slot asynchronously asserts its reset. Even if the PLL stalls high, reset and masking work without a new PLL edge. The stalled clock line may remain high during isolation. Check slot reset and high-impedance pads.

The rising edge of the gated clock launches internal reset release. Keep recovery and removal checks. Verify clock propagation through the source mux to slot registers separately for direct, BP and each intended multiplied mode. Positive slack in a combined clock report alone cannot establish coverage of both mux inputs.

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
and 31, runtime selector isolation,
reselection after reset, one-hot selection, reset containment, rising-edge
release after sufficient reset clock edges, IO isolation,
unselected clock shutdown, and gated-clock pulse width.

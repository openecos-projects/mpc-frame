# IO mapping and reset handoff

[中文说明](../cn/io-map.md)

`FrameTop` exposes `clock`, `reset` and 73 bidirectional pads `user_io[72:0]`. Each `mpc73-v1` design has a single `clock`, `reset` and three 73-bit buses named `io_in`, `io_out` and `io_oe`. The frame handles slot and PLL selection.

| Physical pads | Board drives during reset | User bits at runtime | Reference function at runtime |
| --- | --- | --- | --- |
| `user_io[6:0]` | Slot `design_id[6:0]` | `io_*[72:66]` | GPIO1[28:22] |
| `user_io[59:7]` | No configuration role | `io_*[52:0]` | [Serial interfaces and GPIO](reference-design.md) |
| `user_io[72:60]` | [13 PLL settings](pll.md) | `io_*[65:53]` | GPIO1[21:9] |

User bit `n` maps to physical pad `(n + 7) % 73`. For example, `io_out[0]` drives `user_io[7]`, `io_in[65]` reads `user_io[72]` and `io_oe[72]` controls the direction of `user_io[6]`. The [handoff lock](tapeout.md) lists this mapping in `io_pad_by_bit`.

## Board procedure

1. Supply a continuous 50 MHz board clock. Assert `reset` synchronously for at least 20 rising edges. The chip disables all outputs. Wait for release before driving either group of straps. Simulation leaves one board cycle for turnaround. Allow for actual IO disable time on hardware.
2. Slot 0 is reserved for the reference design. User slots span 1–127. Keep all 20 settings stable across at least the final two rising edges under reset, including setup and hold.
3. Deassert reset synchronously and relinquish both groups of straps. Complete the handoff before chip outputs enable. Avoid permanent strong pulls. Follow the [startup sequence](design-control.md) until the slot exits reset. Empty slots and invalid configurations remain isolated.
4. Pin changes during operation cannot change slots or clocks. Reset to reconfigure. See [PLL settings](pll.md) and the [management register proposal](control-plane.md).

## User design

`io_in[n]` reads the resolved pad level. When `io_oe[n] = 1` the chip drives `io_out[n]`. When `io_oe[n] = 0` the chip releases the pad. Drive defined values on all outputs and enables. Clear unused enables and all enables during reset. Ignore `io_in[72:53]` during reset. Simultaneous board and chip drivers constitute contention even if they drive the same value.

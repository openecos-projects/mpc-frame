# Board pins and user IO

[中文说明](../cn/io-map.md)

`FrameTop` has 117 signal pins plus power and ground. Configuration and management pins remain dedicated. All 94 user pads carry payload exclusively, including during reset.

| Pins | Direction | Count | Purpose |
| --- | --- | --- | --- |
| `clock`, `reset` | Input | 2 | Continuous 50 MHz board clock and synchronous active-high reset |
| `slot_sel[4:0]` | Input | 5 | Slot 0 for the optional reference design and 1–31 for users |
| `pll_en`, `pll_bp`, `pll_n[7:0]`, `pll_select`, `pll_od[1:0]` | Input | 13 | [Direct, BP or programmable multiplier](pll.md) |
| `mgmt_en`, `mgmt_rx` | Input | 2 | High enables management takeover. Connect RX to host TX |
| `mgmt_tx` | Output | 1 | Connect to host RX, idle high |
| `user_io[93:0]` | Bidirectional | 94 | Active slot payload |

## Board procedure

For hardwired use tie `mgmt_en` low and `mgmt_rx` high. Assert `reset` for at least 20 rising board edges with the slot and PLL fields stable across the final two edges. Settings freeze on release. Leave the pins driven. Reset or [mask the manager](control-plane.md) to resample. Empty slots and invalid hardwired multiplication settings stay isolated.

The management UART uses its own RX and TX. Slot 0 retains its UART on `user_io[7]` and `user_io[8]`. Both links can operate simultaneously. Quiesce external drivers and prepare IO for the target slot before switching. See [configuration and recovery](control-plane.md).

## Fixed mapping

User bits 0–72 map to physical pads `(n + 7) % 73`. Bits 73–93 map directly to pads 73–93. The [handoff lock](tapeout.md) lists this mapping in `io_pad_by_bit`.

| Physical pads | User bits | Reference function |
| --- | --- | --- |
| `user_io[6:0]` | `io_*[72:66]` | GPIO1[28:22] |
| `user_io[59:7]` | `io_*[52:0]` | [Serial interfaces and GPIO](reference-design.md) |
| `user_io[72:60]` | `io_*[65:53]` | GPIO1[21:9] |
| `user_io[93:73]` | `io_*[93:73]` | High impedance in slot 0 |

An `mpc94-v1` design connects only `clock`, `reset` and three 94-bit buses. `io_in[n]` reads the resolved pad level. When `io_oe[n]=1` the chip drives `io_out[n]`. Otherwise it releases the pad. Tie unused outputs and enables low and clear all enables during reset. Simultaneous board and chip drives count as contention even at equal levels.

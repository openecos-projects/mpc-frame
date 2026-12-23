# Management registers and a dedicated controller core

[中文说明](../cn/control-plane.md)

## Recommendation

The RTL samples [20 configuration pins during reset](io-map.md). All 73 pads are available to the selected design during operation. Keep this protocol if the board can drive and release both groups reliably. To simplify wiring, add settings or provide readback, consider a serial target, registers and an always-on hardware sequencer. A dedicated core becomes useful for autonomous boot, multiple profiles or field-updatable policies. The following alternatives are proposals only.

| Option | Source and pins | Trade-offs |
| --- | --- | --- |
| Parallel sampling | The board supplies 7 slot and 13 PLL bits | Shortest boot protocol, no firmware. Coordinate turnaround on 20 pins |
| Serial target and registers | Reuse chip select, clock and data input, with an optional fourth pin for readback | Fewer board connections, extensibility and diagnostics. Add framing, validation, timeout and clock crossing logic |
| Always-on core with the same registers | Fixed policy in ROM, external storage or host commands | Autonomous decisions, calibration and recovery. Add independent boot resources, a bus, memory, firmware and a watchdog |

A processor still needs a configuration source. ROM can supply defaults. Field changes require an input channel. Boot from external flash needs explicit bus ownership and handoff to the reference design. Neither alternative increases runtime IO capacity. Borrowing pins only during reset removes external management access after boot. Online access requires a reserved channel or an agreed shutdown and handoff protocol.

## Ownership

Use the ungated 50 MHz board clock and a separate power-on reset. Keep the receiver and management logic active while holding the slots in reset. Booting management software on the NPC in slot 0 creates a circular dependency. `FrameTop` can omit the reference design and unselected slots have no running clock.

The frame consumes the slot, gating, PLL and reset settings. User logic can run only after these decisions and needs no global register access. Keep the five ports and single `clock`. A future version could expose a read-only snapshot of application parameters to the selected slot. Hold the word stable until the receiving domain acknowledges it. Synchronize the request and acknowledgement so the receiver captures a complete word. If capture must precede startup, supply a clock to an independent receiver before waiting for acknowledgement from that domain.

## Proposed minimum register set

Align registers to 32 bits. Use `CFG_SHADOW[19:0] = {pll_en, pll_bp, N[7:0], SELECT, OD[1:0], slot[6:0]}` with the upper 12 bits reserved and zero. Slot 42 at 100 MHz gives `(0x1103 << 7) | 42 = 0x881AA`.

| Offset | Name | Behavior |
| --- | --- | --- |
| `0x00` | `CFG_SHADOW` | Management read/write. Stage a candidate without changing clocks |
| `0x04` | `APPLY` | Write one to request an atomic update. Reject while busy. Freeze the accepted word |
| `0x08` | `CFG_ACTIVE` | Read-only last successful configuration. Consult `RUNNING` for current availability |
| `0x0C` | `STATUS` | Read-only busy, running, clock activity, invalid configuration, timeout and fault reason |

1. Initially accept commits only while slots are in reset. At a 1 MHz serial clock, 32 bits alone take 32 µs. The current minimum of 20 board cycles is 0.4 µs. Extend reset at the host or defer slot release in hardware. Budget extra time for commands, integrity checks and acknowledgement.
2. Validate the entire frame, slot presence and [clock settings](pll.md) in hardware. Ignore unused fields in direct and BP modes. Keep outputs isolated and record errors on invalid or incomplete transfers and timeouts.
3. Keep outputs disabled and resets asserted. Confirm the gates are closed before applying the settings. Wait for board turnaround, then use the existing startup and activity checks to clock and release the slot. Activity alone cannot establish lock. The always-on domain handles clock loss, isolation and diagnostics. Require explicit policy and a new reset sequence before starting a predefined safe design at 50 MHz.
4. Online slot changes would require draining transactions, handing over peripherals and IO, isolating and resetting the old slot, then restarting. Prevent software from switching a live clock directly. Preserve the commit protocol if a core is added. Arbitrate concurrent writers.

## Verification for a future implementation

Compare area, timing, boot latency and storage using the same assembly, PDK and ECC. Exercise systems without slot 0, truncated frames, repeated commits, empty slots, clock loss, interrupted reset, firmware recovery and IO contention. Check clock and reset crossings and gated pulse widths. Current validation covers the parallel protocol only.

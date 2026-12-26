# Dual configuration and management UART

[中文说明](../cn/control-plane.md) · [Board pins](io-map.md) · [Shared PLL](pll.md)

[FrameTop](../../rtl/FrameTop.sv) contains a private NPC with read-only firmware. The controller uses the ungated 50 MHz board clock and dedicated `mgmt_rx` and `mgmt_tx` pins. Its address space, serial link and firmware are independent of slot 0. It consumes no design slot. A user macro connects to `clock`, `reset` and three 109-bit IO buses. The default assembly contains only the reference SoC in slot 0 and no user macros.

## Startup and priority

| Condition | Action |
| --- | --- |
| External reset | Clear management state, isolate user outputs and sample the dedicated pins |
| `mgmt_en=0` | Mask and reset the controller in hardware. TX idles high. Start from the pin settings |
| `mgmt_en=1` before takeover | Retain the hardwired configuration. Reads, staging and rejected commits leave the live design unchanged |
| Valid APPLY | Give the controller priority. Commit all PLL and slot fields together. Stop before applying again |
| STOP | Keep management ownership. Stop clocks, assert resets and isolate all slots until a commit or hardware override |

The priority follows [digital-soc's selection policy](https://github.com/XHTimmo/digital-soc). The frame defines its own UART protocol and needs no EEPROM. Keep the board clock running and follow the [reset sequence](design-control.md). To keep all slots idle until the first command, reserve and select an empty slot. All 16 binary PLL pin combinations are valid. Drive all inputs to defined levels.

**Fault recovery** Quiesce external devices and avoid conflicting IO drivers. Set the hardwired fields before holding `mgmt_en` low. Keep the fields stable for at least two board cycles before masking and 30 cycles after. Hardware synchronizes the mask, isolates the design, captures the pin configuration and starts it independently of firmware or UART responses. Alternatively assert board reset with management disabled. Enabling again boots fresh ROM state. Allow for PLL startup in BP or multiplier mode. Switching resets slot state.

[Hardware isolation](../../rtl/FrameConfigControl.sv) applies to takeover, stop, restart and mask transitions. During a live switch the old PLL configuration stays frozen for 20 board cycles. Four further cycles capture the target before normal slot startup. Stop before changing external IO drive. Illegal bus accesses or requests pending for 4096 board cycles latch a fault and isolate a managed slot. The watchdog does not detect an idle firmware loop. Clock loss and command timeouts still require a recovery decision. The board clock must remain active.

A fault takes priority over a simultaneous acknowledgement. Late writes complete with a bus error and cannot change staged or active settings or take ownership. Before takeover, the hardwired slot keeps running. After takeover, the slot stays isolated. Deassert `mgmt_en` or reset to clear the fault.

## Host

Install pyserial and use [host.py](../../management/host.py). Wait for each response. These commands stop the current design and start slot 0 at 100 MHz.

```sh
python3 -m pip install pyserial
python3 integration/management/host.py /dev/ttyUSB0 status
python3 integration/management/host.py /dev/ttyUSB0 stop
python3 integration/management/host.py /dev/ttyUSB0 start 0 100
```

Choose `direct` (50 MHz), `bp` (25 MHz), a MHz value from `100`, `150`, `200`, `250`, `300`, `350`, `400`, or a [matching decimal tuple](pll.md) `N,SELECT,OD`. Avoid wiring DTR or RTS to trigger unintended board reset on open. Use a trusted host. The protocol has no authentication. On timeout check status before retrying or use the hardware mask.

## Wire protocol

The UART uses 115200 8N1, idle high, least significant bit first within each byte and 434 board clocks per bit. Request and reply are six bytes each. Send header `A5` for a request or `5A` for a reply, followed by a big-endian 32-bit word and CRC-8 over the preceding five bytes. Use polynomial `0x07`, initial value zero, no reflection and no final XOR. Bad stops, invalid CRC and an idle gap of at least 32 bit times (13,888 clocks) from the end of the full stop bit to the next start bit discard the partial request. Allow only one outstanding transaction.

UART accepts the full PLL fields independently of `pll_cfg`. The 20-bit profile is `{pll_en, pll_bp, pll_n[7:0], pll_select, pll_od[1:0], 2'b00, slot_sel[4:0]}`. Slot IDs are 0–31. Bits 6 and 5 must be zero. If either is set, STAGE returns `0x10000001` and preserves the shadow register. Slot 0 at 100 MHz uses `0x88180`.

| Command | Action and response |
| --- | --- |
| `0x10000000 \| profile` | STAGE saves and echoes a profile, even while running |
| `0x20000000` | APPLY checks staging, occupancy, PLL legality and stop state. It returns the committed profile. Poll for startup separately |
| `0x30000000` / `0x40000000` | ACTIVE / SHADOW read the last managed commit or staged value. Neither reads the external pins |
| `0x50000000` | STATUS bits 7 through 1 report ownership, stop delay, PLL fault, requested run, staged profile, managed slot running and rejected commit. Other bits read zero |
| `0x60000000` | STOP isolates slots and returns zero. Stored values remain available |

An invalid command or reserved field returns `0x10000001`, a rejected APPLY returns `0x10000002`, a bus fault or service timeout returns `0x20000000` and unbooted firmware returns `0x40000000`. A corrupt frame can produce no reply. After STOP, stage another profile or apply an existing pending value.

## Implementation and verification

[FrameManager](../../rtl/FrameManager.sv) maps a 1 KiB ROM at `0x30000000` and private registers at `0x10000000`. Offsets 0, 4, 8, 12, 16, 20, 24 and 28 address shadow, apply, active, status, request, reply, boot completion and stop. Firmware polls internal status bit 0. The [CPU generator](../../scripts/management.py) verifies the source digest and isolates the NPC namespace.

The manager fetches instructions from `ics55_ecos_rom_256x32_m8_b1` at `u_manager/u_rom`. The ROM samples the address on the rising edge of the 50 MHz board clock with active-low `CEB`. Both `MARE` and `MAR` are tied low. Reads become available one board cycle after reset release. The address handshake fetches the first word. Each accepted non-final beat advances a four-word incrementing burst. Backpressure disables the chip select and holds the data. Reset discards any outstanding response.

The [firmware image](../../management/control.romcode) encodes little-endian RV32I instructions in ascending word order starting at index zero. Each line is a 32-bit binary word, MSB first. Unused addresses contain `0x00000013`. Run `make management-rom-test` for all addresses and disabled reads on the portable model. Run `make management-core-test` for bursts, backpressure, reset and firmware behavior. After a firmware change, [request matching compiler views](ecc.md). Multiple images can share a cell name.

After editing [control.S](../../management/control.S), run `python3 integration/management/build.py --update` and `make management-rom-check` with RISC-V GNU binutils. Use `make management-test` for the standalone CPU, UART, fault masking and host tests. Protocol tests use 434 clocks per bit and the host fixture uses 16 for speed. `make technology-test` exchanges commands through process pads on the slot-0-only handoff. Board signal integrity, packaging, electrical checks and all-mode timing require separate verification.

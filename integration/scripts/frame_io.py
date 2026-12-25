"""Board dimensions shared by assembly, handoff and ECC checks."""

SLOT_BITS = 5
SLOT_COUNT = 1 << SLOT_BITS
IO_WIDTH = 109
# Bits 0..72 follow the reference peripherals. Bits 73..108 map one to one.
IO_PAD_BY_BIT = [*range(7, 73), *range(7), *range(73, IO_WIDTH)]


def occupancy(slots):
    """SystemVerilog literal for a validated set of populated slots."""
    mask = sum(1 << slot for slot in slots)
    return f"{SLOT_COUNT}'h{mask:0{SLOT_COUNT // 4}x}"

# Always-on management firmware. Keep to the low 16 integer registers of NPC.
# 0x10000000 + 0 shadow, 4 apply, 8 active, 12 status,
#              16 UART request, 20 reply/ack, 24 boot complete, 28 stop.
.section .text
.globl _start
_start:
    lui   x1, 0x10000
    li    x2, 1
    sw    x2, 24(x1)
poll:
    lw    x3, 12(x1)
    andi  x3, x3, 1
    beqz  x3, poll
    lw    x4, 16(x1)
    srli  x5, x4, 20
    li    x6, 0x100
    beq   x5, x6, stage
    li    x6, 0x20000000
    beq   x4, x6, commit
    li    x6, 0x30000000
    beq   x4, x6, active
    li    x6, 0x40000000
    beq   x4, x6, shadow
    li    x6, 0x50000000
    beq   x4, x6, status
    li    x6, 0x60000000
    beq   x4, x6, stop
invalid:
    li    x7, 0x10000001
    j     reply
stop:
    sw    x2, 28(x1)
    li    x7, 0
    j     reply
stage:
    # Reject slot numbers above 31 before touching the shadow register.
    andi  x7, x4, 0x60
    bnez  x7, invalid
    slli  x4, x4, 12
    srli  x4, x4, 12
    sw    x4, 0(x1)
shadow:
    lw    x7, 0(x1)
    j     reply
commit:
    sw    x2, 4(x1)
    lw    x3, 12(x1)
    andi  x3, x3, 2
    beqz  x3, active
    li    x7, 0x10000002
    j     reply
active:
    lw    x7, 8(x1)
    j     reply
status:
    lw    x7, 12(x1)
    andi  x7, x7, 254
reply:
    sw    x7, 20(x1)
    j     poll

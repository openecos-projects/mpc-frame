"""Configure the frame via its dedicated management UART (115200 8N1)."""
import argparse

STAGE, APPLY, ACTIVE, SHADOW, STATUS, STOP = (i << 28 for i in range(1, 7))
RUNNING, ENABLED, CLOCK_FAULT, DRAINING, OWNED = 4, 16, 32, 64, 128
PRESETS = {'100': '32,0,3', '150': '24,0,2', '200': '32,0,2', '250': '40,0,2',
           '300': '24,0,1', '350': '28,0,1', '400': '32,0,1'}


def encode(slot, clock):
    """Accept direct, bp, a MHz preset or an exact N,SELECT,OD tuple."""
    if not 0 <= slot < 32:
        raise ValueError('slot must be 0..31')
    if clock == 'direct':
        word = 0
    elif clock == 'bp':
        word = 0x1800
    else:
        n, select, od = map(int, PRESETS.get(clock, clock).split(','))
        vco = 25 * n * (1 + select)
        if (select not in (0, 1) or od not in range(4) or n < 17 or not 500 <= vco <= 1200
                or vco % (50 << od) or not (100 << od) <= vco <= (400 << od)):
            raise ValueError('PLL output must be 100 to 400 MHz in 50 MHz steps with a valid VCO')
        word = 0x1000 | (n << 3) | (select << 2) | od
    # Bits 6:5 are reserved. PLL fields occupy bits 19:7.
    return (word << 7) | slot


def crc8(data):
    value = 0
    for byte in data:
        value ^= byte
        for _ in range(8):
            value = ((value << 1) ^ (0x07 if value & 0x80 else 0)) & 0xff
    return value


def packet(word):
    body = b'\xa5' + word.to_bytes(4, 'big')
    return body + bytes([crc8(body)])


class Manager:
    """Use one request at a time. The transport exchanges six-byte packets."""

    def __init__(self, transfer, attempts=32):
        self.transfer = transfer
        self.attempts = attempts

    def command(self, word):
        data = self.transfer(packet(word))
        if len(data) != 6:
            raise TimeoutError('incomplete management reply, check mgmt_en and UART wiring')
        if data[0] != 0x5a or data[-1] != crc8(data[:-1]):
            raise ValueError('invalid UART header or CRC')
        reply = int.from_bytes(data[1:5], 'big')
        if reply == 0x20000000:
            raise RuntimeError('management fault, mask the CPU or reset the board')
        if reply == 0x40000000:
            raise RuntimeError('management firmware has not booted')
        if reply >= 1 << 28:
            raise RuntimeError(f'command rejected with 0x{reply:08x}')
        return reply

    def stop(self):
        if self.command(STOP) != 0:
            raise RuntimeError('invalid STOP reply')
        for _ in range(self.attempts):
            status = self.command(STATUS)
            if status & OWNED and not status & (DRAINING | ENABLED | RUNNING):
                return
        raise TimeoutError('slot did not stop')

    def start(self, slot, clock='direct'):
        profile = encode(slot, clock)
        if self.command(STATUS) & (ENABLED | DRAINING):
            raise RuntimeError('issue STOP before reconfiguration')
        for word in (STAGE | profile, APPLY, ACTIVE):
            if self.command(word) != profile:
                raise RuntimeError('management readback mismatch')
        for _ in range(self.attempts):
            status = self.command(STATUS)
            if status & CLOCK_FAULT:
                raise RuntimeError('clock fault, inspect source and issue STOP')
            if status & (RUNNING | ENABLED | OWNED) == RUNNING | ENABLED | OWNED:
                return profile
        raise TimeoutError('slot not running')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', help='serial port, e.g. /dev/ttyUSB0')
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('status')
    sub.add_parser('stop')
    start = sub.add_parser('start')
    start.add_argument('slot', type=int)
    start.add_argument('clock', help='direct, bp, 100 to 400 MHz in steps of 50, or N,SELECT,OD')
    args = parser.parse_args()
    try:
        from serial import Serial
    except ImportError:
        parser.error('install pyserial to access a physical UART')
    with Serial(args.port, 115200, timeout=1, write_timeout=1) as port:
        port.reset_input_buffer()

        def transfer(data):
            if port.write(data) != len(data):
                raise IOError('incomplete UART request')
            return port.read(6)

        manager = Manager(transfer)
        if args.action == 'start':
            print(f'profile 0x{manager.start(args.slot, args.clock):05x}')
        elif args.action == 'stop':
            manager.stop()
            print('stopped')
        else:
            status = manager.command(STATUS)
            print(f'status 0x{status:02x}')
            if status & OWNED:
                print(f'active 0x{manager.command(ACTIVE):05x}')
            else:
                print('hardwired mode')


if __name__ == '__main__':
    main()

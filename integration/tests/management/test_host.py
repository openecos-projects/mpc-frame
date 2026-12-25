"""Run the Python host directly against the HDL serial interface."""
from pathlib import Path
import subprocess
import sys


def main():
    if len(sys.argv) < 3:
        raise SystemExit('usage: test_host.py HOST_DIRECTORY SIMULATOR [ARGS...]')
    host_dir = Path(sys.argv[1]).resolve()
    if not (host_dir / 'host.py').is_file():
        raise SystemExit('missing host.py')
    sys.path.insert(0, str(host_dir))
    from host import Manager, encode, crc8, STATUS

    for slot, setting in [(32, 'direct'), (-1, 'bp'), (0, '19,0,0'), (0, '25,1,3'),
                          (1, '32,0,4'), (2, '32,2,0'), (0, '125'), (0, '450'),
                          (0, '20,1,3'), (0, '36,0,1'), (0, '17,1,2'), (0, '24,1,0')]:
        try:
            encode(slot, setting)
        except ValueError:
            continue
        raise AssertionError((slot, setting))

    assert encode(31, '100') == 0x8819f
    assert crc8(b'123456789') == 0xf4
    for data, error in [(b'', TimeoutError), (bytes(6), ValueError),
                        (b'\x5a' + bytes(5), ValueError)]:
        try:
            Manager(lambda _: data).command(STATUS)
        except error:
            continue
        raise AssertionError('invalid UART reply accepted')

    with subprocess.Popen(sys.argv[2:], text=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as sim:
        def transfer(data):
            print(data.hex(), file=sim.stdin, flush=True)
            for line in sim.stdout:
                if 'BUS CONFLICT' in line or 'FATAL:' in line:
                    raise RuntimeError(line)
                if line.startswith('UART_REPLY '):
                    return bytes.fromhex(line.split()[1])
            raise RuntimeError('simulation ended before reply')

        try:
            host = Manager(transfer)
            for mode, expected in [('100', 0x88180), ('150', 0x86100), ('200', 0x88100),
                                   ('250', 0x8a100), ('300', 0x86080), ('350', 0x87080),
                                   ('400', 0x88080), ('direct', 0), ('bp', 0xc0000),
                                   ('20,1,2', 0x85300)]:
                profile = host.start(0, mode)
                assert profile == expected, hex(profile)
                host.stop()
            try:
                host.start(31)
            except RuntimeError as exc:
                assert '0x10000002' in str(exc), exc
            else:
                raise AssertionError('empty slot accepted')
        finally:
            sim.stdin.close()
        if sim.wait(timeout=10):
            raise RuntimeError('host simulator failed')
    print('PYTHON UART HOST PASS')


if __name__ == '__main__':
    main()

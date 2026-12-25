"""Build the private boot ROM, checking the committed image by default."""
import argparse
import os
from pathlib import Path
import struct
import subprocess


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--update', action='store_true')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    out = root / 'build/management/firmware'
    out.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get('CROSS_COMPILE', 'riscv64-unknown-elf-')

    def run(tool, *flags):
        subprocess.run([prefix + tool, *flags], cwd=out, check=True)

    run('as', '-march=rv32i', '-mabi=ilp32', '-o', 'control.o', Path(__file__).with_name('control.S'))
    run('ld', '-m', 'elf32lriscv', '--no-relax', '-Ttext=0x30000000', '-e', '_start',
        '-o', 'control.elf', 'control.o')
    run('objcopy', '-O', 'binary', '-j', '.text', 'control.elf', 'control.bin')
    image = (out / 'control.bin').read_bytes()
    if not 0 < len(image) <= 1024 or len(image) % 4:
        raise SystemExit('Invalid boot ROM size')
    words = [word for word, in struct.iter_unpack('<I', image)]
    # The compiler consumes one MSB-first binary word per line, in address order.
    data = ''.join(f'{word:032b}\n' for word in words + [0x13] * (256 - len(words))).encode()
    path = Path(__file__).with_name('control.romcode')
    if args.update:
        path.write_bytes(data)
    if path.read_bytes() != data:
        raise SystemExit('Management ROM mismatch. Review control.S and regenerate with --update.')
    print(f'Management ROM verified ({len(image)} bytes)')


if __name__ == '__main__':
    main()

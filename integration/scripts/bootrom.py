"""Management firmware, portable model and compiler view verification."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
CODE = ROOT / 'integration/management/control.romcode'
CELL = 'ics55_ecos_rom_256x32_m8_b1'
CONFIG = dict(words=256, bits=32, mux=8, bank=1, vt=0, lowPower=0, busFormat=1,
              ring='ringless', corner='TT1P2V25CCTYP')
CORNERS = dict(MAX='ss1p08v125ccmax', WCL='ss1p08vm40ccmax', TYP='tt1p2v25cctyp',
               MIN='ff1p32vm40ccmin', ML='ff1p32v125ccmin')
FILES = [CELL + suffix for suffix in ('.romcode', '.lef', '.gds', '.v', '_core.v', '_stub.v', '.ds')]
FILES += [f'{CELL}_{corner}.lib' for corner in CORNERS.values()]
LOCATION = ROOT / '.local/management-rom.path'
MODEL = 'FrameRomModel.sv'
STUB = 'FrameRomBlackbox.sv'


def image():
    data = CODE.read_bytes()
    lines = data.splitlines(keepends=True)
    if len(lines) != 256 or any(len(line) != 33 or line[-1:] != b'\n'
                                or line[:-1].strip(b'01') for line in lines):
        raise ValueError('Expected 256 binary words of 32 bits in control.romcode')
    return data


def contract():
    return {'cell': CELL, 'instance': 'u_manager/u_rom', 'config': CONFIG,
            'code_sha256': sha256(image()).hexdigest(), 'base': '0x30000000',
            'clock_hz': 50000000, 'latency_cycles': 1}


def render(directory):
    """Keep the portable simulation independent of the simulator's working directory."""
    ports = f"""module {CELL} (
  input wire [7:0] A, input wire CLK, CEB, MARE, input wire [3:0] MAR,
  output wire [31:0] Q
);
"""
    (directory / STUB).write_text('(* blackbox *) ' + ports + 'endmodule\n')
    words = [f"32'h{int(line, 2):08x}" for line in image().splitlines()]
    # Word zero occupies the least significant slice.
    contents = ',\n    '.join(', '.join(words[i:i+4][::-1]) for i in range(252, -1, -4))
    (directory / MODEL).write_text('// Portable functional model. Normal read mode only.\n' + ports + """
  localparam logic [8191:0] IMAGE = {
    """ + contents + """
  };
  logic [31:0] value;
  always @(posedge CLK)
    if (!CEB) value <= IMAGE[A*32 +: 32];
  assign Q = value;
endmodule
""")


def verify(directory):
    """Bind a complete set of physical and simulation views to the firmware."""
    record = json.loads((directory / 'generation.json').read_text())
    if (record['tool'] != 'rom' or record['name'] != CELL or record['config'] != CONFIG
            or record['romContentSha256'] != contract()['code_sha256']):
        raise ValueError('Compiler configuration or firmware mismatch. Run make management-rom-setup.')
    hashes = {item['name']: item['sha256'] for item in record['files']}
    if len(hashes) != len(record['files']):
        raise ValueError('Duplicate ROM compiler file records')
    actual = {name: sha256((directory / name).read_bytes()).hexdigest() for name in FILES}
    for name, digest in actual.items():
        if hashes.get(name) != digest:
            raise ValueError(f'ROM compiler file mismatch: {name}')
    if (directory / (CELL + '.romcode')).read_bytes() != image():
        raise ValueError('Compiler ROM bytes differ from control.romcode')
    return {**contract(), 'runtime': record['runtime'], 'versions': record['versions'],
            'files': actual, 'corners': CORNERS}


def source():
    if os.getenv('ICS55_ROM_ROOT'):
        return Path(os.environ['ICS55_ROM_ROOT']).resolve()
    if not LOCATION.is_file():
        raise ValueError('Set ICS55_ROM_ROOT or run make management-rom-setup with ROM_COMPILER_URL')
    return Path(LOCATION.read_text().strip())


def stage(destination):
    directory = source()
    original = verify(directory)
    destination.mkdir(parents=True, exist_ok=True)
    for name in ['generation.json', *FILES]:
        shutil.copyfile(directory / name, destination / name)
    if verify(destination) != original:
        raise ValueError('ROM views changed during staging')
    return original


def ensure(url):
    if not url:
        raise ValueError('Set ROM_COMPILER_URL to the compiler service base URL')
    base = url.rstrip('/')
    payload = json.dumps({'name': CELL, 'romCode': {'mode': 'upload', 'text': image().decode('ascii')}})
    submit = Request(base + '/api/artifacts/ensure', payload.encode(), {'Content-Type': 'application/json'})
    request = submit
    deadline = time.monotonic() + 300
    while time.monotonic() < deadline:
        try:
            with urlopen(request, timeout=30) as reply:
                result = json.load(reply)
        except HTTPError as exc:
            if exc.code == 404 and request is not submit:
                request = submit
            elif exc.code != 409 or not exc.headers.get('Retry-After'):
                raise
            time.sleep(int(exc.headers.get('Retry-After', 2)))
            continue
        if result['status'] == 'ready':
            return Path(result['path']).resolve()
        if result['status'] != 'building':
            raise ValueError(result.get('message', 'ROM compilation failed'))
        if request is submit:
            request = Request(base + result['statusUrl'])
        time.sleep(2)
    raise ValueError('Timed out waiting for the ROM compiler')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    options = parser.add_mutually_exclusive_group(required=True)
    options.add_argument('--install', action='store_true')
    options.add_argument('--stage', type=Path)
    options.add_argument('--render', type=Path)
    args = parser.parse_args()
    if args.render:
        args.render.mkdir(parents=True, exist_ok=True)
        render(args.render)
        return
    if args.install:
        directory = ensure(os.getenv('ROM_COMPILER_URL'))
        metadata = verify(directory)
        LOCATION.parent.mkdir(parents=True, exist_ok=True)
        LOCATION.write_text(str(directory) + '\n')
    else:
        metadata = stage(args.stage)
    print(f"Verified {CELL} firmware {metadata['code_sha256']} and {len(FILES)} compiler views")


if __name__ == '__main__':
    try:
        main()
    except (KeyError, ValueError, OSError) as error:
        raise SystemExit(str(error)) from error

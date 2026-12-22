#!/usr/bin/env python3
"""Map the standalone 66-bit output/OE selector and time one netlist per occupancy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import signal

ROOT = Path(__file__).resolve().parents[2]
CORNERS = ('tt_v1p2_25c', 'ss_v1p08_125c', 'ss_v1p08_-40c', 'ff_v1p32_125c', 'ff_v1p32_-40c')
CASES = {'single': [0], 'sparse': [0, 1, 63, 127], 'full': list(range(128))}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def libraries(pdk):
    manifest = pdk / 'sha256/release-files.sha256'
    if digest(manifest) != '77c49f7178ad3ec91a6be653c98147d8fc76a0885e4bcfbf29ebed8df02ddab3':
        raise ValueError('expected ICsprout55 release manifest at commit 525ac377')
    expected = {name: sha for sha, name in (row.split() for row in manifest.read_text().splitlines() if row)}
    result = {}
    for corner in CORNERS:
        name = f'IP/STD_cell/ICsprout55_SC9T_BASIC_SVT/liberty/ICsprout55_9TSVT_{corner}_basic_nldm.lib'
        path = pdk / name
        if digest(path) != expected.get(name):
            raise ValueError(f'PDK digest mismatch for {name}')
        result[corner] = path, expected[name]
    return result


def bench(slots, with_mask):
    mask = sum(1 << slot for slot in slots)
    params = f"#(.DESIGN_PRESENT(128'h{mask:032x})) " if with_mask else ""
    width = 66 * len(slots)
    assignments = []
    for i in range(128):
        for name in ('data', 'oe'):
            value = f'{name}_i[{slots.index(i)*66} +: 66]' if i in slots else "'0"
            assignments.append(f'  assign {name}[{i}] = {value};')
    return f"""module MuxBench(input wire enable, input wire [6:0] sel,
    input wire [{width-1}:0] data_i, oe_i, output wire [65:0] data_o, oe_o);
  wire [127:0][65:0] data, oe;
{chr(10).join(assignments)}
  DesignIoMux {params}dut(enable, sel, data, oe, data_o, oe_o);
endmodule
"""


def run(command, work, log, **variables):
    with (work / log).open('w') as stream:
        with subprocess.Popen(command, cwd=work, env={**os.environ, **variables},
                              stdout=stream, stderr=subprocess.STDOUT, start_new_session=True) as result:
            try:
                result.wait(timeout=240)
            except subprocess.TimeoutExpired as exc:
                os.killpg(result.pid, signal.SIGKILL)
                raise RuntimeError(f'tool timeout, see {work / log}') from exc
    text = (work / log).read_text()
    if result.returncode or re.search(r'^Error:', text, re.M):
        raise RuntimeError(f'{command[0]} failed, see {work / log}')
    return text


def extract(pattern, text):
    match = re.search(pattern, text, re.M)
    if not match:
        raise ValueError(f'missing report field {pattern}')
    return float(match[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rtl', type=Path, default=ROOT / 'integration/rtl/DesignIoMux.sv')
    parser.add_argument('--label', default='current')
    parser.add_argument('--legacy', action='store_true', help='benchmark a selector without DESIGN_PRESENT')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', args.label):
        parser.error('label must be a directory name')
    if not os.getenv('ICS55_PDK_ROOT'):
        parser.error('set ICS55_PDK_ROOT to an ICsprout55 checkout with the NLDM release installed')
    libs = libraries(Path(os.environ['ICS55_PDK_ROOT']).resolve())
    yosys = os.getenv('YOSYS', 'yosys')
    sta = os.getenv('OPENSTA', 'sta')
    out = ROOT / 'build/mux-ppa' / args.label
    out.mkdir(parents=True, exist_ok=True)
    report = out / 'summary.json'
    report.unlink(missing_ok=True)
    script = Path(__file__).with_name('mux_sta.tcl')
    info = {'rtl_sha256': digest(args.rtl), 'script_sha256': digest(Path(__file__)),
            'sta_sha256': digest(script), 'libraries': {k: v[1] for k, v in libs.items()},
            'yosys': subprocess.check_output([yosys, '-V'], text=True).strip(),
            'opensta': subprocess.check_output([sta, '-version'], text=True).strip(), 'cases': {}}
    for name, slots in CASES.items():
        work = out / name
        work.mkdir(exist_ok=True)
        (work / 'DesignIoMux.sv').write_bytes(args.rtl.read_bytes())
        (work / 'MuxBench.sv').write_text(bench(slots, not args.legacy))
        (work / 'abc.constr').write_text('set_driving_cell BUFX4_9TSVT\nset_load 10.0\n')
        tt = libs[CORNERS[0]][0]
        (work / 'synth.ys').write_text(f"""read_slang --top MuxBench DesignIoMux.sv MuxBench.sv
synth -flatten -noabc -top MuxBench
abc -liberty "{tt}" -constr abc.constr
clean
stat -liberty "{tt}"
write_verilog -noattr -noexpr -nodec mapped.v
""")
        synth = run([yosys, '-Q', '-m', 'slang', '-s', 'synth.ys'], work, 'synth.log', TMPDIR=str(out))
        area = extract(r'Chip area for module .*?:\s+([.\d]+)', synth)
        case = {'slots': slots, 'wrapper_sha256': digest(work / 'MuxBench.sv'),
                'area_um2': area, 'netlist_sha256': digest(work / 'mapped.v'), 'corners': {}}
        info['cases'][name] = case
        for corner, (lib, _) in libs.items():
            text = run([sta, '-no_init', '-exit', str(script)], work, f'{corner}.log', LIB=str(lib))
            slack = extract(r'([-\d.]+)\s+slack \(', text)
            payload_slack = extract(r'([-\d.]+)\s+slack \(', text.split('PAYLOAD')[1])
            power = extract(r'^Total\s+\S+\s+\S+\s+\S+\s+(\S+)', text)
            violations = text.split('ELECTRICAL')[1].count('(VIOLATED)')
            case['corners'][corner] = dict(slack_ns=slack, payload_slack_ns=payload_slack,
                                             total_w=power, violations=violations)
            print(f'{name:7} {corner:16} {area:.1f} um^2  slack {slack:.4f} ns  '
                  f'payload slack {payload_slack:.4f} ns  {power * 1e3:.4f} mW  slew/cap violations {violations}', flush=True)
    report.write_text(json.dumps(info, indent=2) + '\n')
    if any(c['slack_ns'] < 0 or c['violations'] for case in info['cases'].values()
           for c in case['corners'].values()):
        raise SystemExit('selector violates timing or electrical limits')


if __name__ == '__main__':
    main()

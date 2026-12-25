#!/usr/bin/env python3
"""Evaluate the combinational IO selector using ECC syn_sta projects."""
import argparse
import json
from pathlib import Path
import re
import hashlib
import sys

from frame_io import IO_WIDTH, SLOT_BITS, SLOT_COUNT, occupancy
from ecc_flow import (CONFIG, CORNERS, ROOT, digest, environment, initialise,
                      invoke, pdk_inputs, run, technology)

CASES = {'single': [0], 'sparse': [0, 1, 15, 31], 'full': list(range(SLOT_COUNT))}


def bench(slots, with_mask):
    params = f"#(.DESIGN_PRESENT({occupancy(slots)})) " if with_mask else ""
    width = IO_WIDTH * len(slots)
    assignments = []
    for i in range(SLOT_COUNT):
        for name in ('data', 'oe'):
            value = f'{name}_i[{slots.index(i) * IO_WIDTH} +: {IO_WIDTH}]' if i in slots else "'0"
            assignments.append(f'  assign {name}[{i}] = {value};')
    return f"""module MuxBench(input wire budget_clock, enable, input wire [{SLOT_BITS-1}:0] sel,
    input wire [{width-1}:0] data_i, oe_i, output wire [{IO_WIDTH-1}:0] data_o, oe_o);
  wire [{SLOT_COUNT-1}:0][{IO_WIDTH-1}:0] data, oe;
{chr(10).join(assignments)}
  DesignIoMux {params}dut(enable, sel, data, oe, data_o, oe_o);
endmodule
"""


def metrics(project):
    workspace = project / 'impl'
    steps = json.loads((workspace / 'home/flow.json').read_text())['steps']
    step = next(item for item in steps if item['name'] == 'synthesis')
    if step['state'] != 'Success':
        raise ValueError(f'ECC synthesis did not succeed in {project}')
    work = workspace / step['directory']
    feature = work / 'feature'
    stats = json.loads((feature / 'synthesis_stat.json').read_text())['design']
    sta = feature / 'post_synthesis'
    qor = json.loads((sta / 'qor_summary.json').read_text())
    paths = json.loads((sta / 'timing_paths.json').read_text())['paths']
    # ECC can finish synthesis even when STA is unavailable. Require evidence
    # that setup paths use the explicit one-cycle budget (including IO delays).
    setup = [p for p in paths if p['analysis_type'] == 'setup']
    if not setup or any(p['required_ns'] > 9.001 for p in setup):
        raise ValueError(f'Missing or invalid one-cycle setup report in {sta}')
    result = {key: qor['design_statistics'][key] for key in ('cap', 'fanout', 'tran')}
    result.update(area_um2=stats['area'], cells=stats['num_cells'],
                  netlist_sha256=digest(work / 'output/MuxBench_synthesis.v.gz'))
    for check in ('setup', 'hold'):
        result[check] = qor['summary'][check]
    result['passed'] = (all(result[k] == 0 for k in ('cap', 'fanout', 'tran')) and
                        all(result[k]['wns'] >= 0 and result[k]['nvp'] == 0 for k in ('setup', 'hold')))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rtl', type=Path, default=ROOT / 'integration/rtl/DesignIoMux.sv')
    parser.add_argument('--label', default='current')
    parser.add_argument('--legacy', action='store_true', help='selector without DESIGN_PRESENT')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', args.label):
        parser.error('label must be a directory name')
    ecc, root = environment()
    inputs = pdk_inputs(root)
    out = ROOT / 'build/ecc/mux' / args.label
    out.mkdir(parents=True, exist_ok=False)
    # A run spans 15 projects. All of them must use the exact bytes hashed here.
    rtl = args.rtl.read_bytes()
    timing = (CONFIG / 'mux.toml').read_bytes()
    info = {'rtl_sha256': hashlib.sha256(rtl).hexdigest(), 'script_sha256': digest(Path(__file__)),
            'timing_sha256': hashlib.sha256(timing).hexdigest(), 'cases': {}}
    failed = []
    for name, slots in CASES.items():
        wrapper = bench(slots, not args.legacy).encode()
        case = {'slots': slots, 'corners': {}, 'wrapper_sha256': hashlib.sha256(wrapper).hexdigest()}
        info['cases'][name] = case
        for corner, _, process, _ in CORNERS:
            project = out / name / corner
            view = initialise(project, ecc, root, inputs)
            (project / 'DesignIoMux.sv').write_bytes(rtl)
            (project / 'timing.toml').write_bytes(timing)
            (project / 'MuxBench.sv').write_bytes(wrapper)
            (project / 'filelist.f').write_text('DesignIoMux.sv\nMuxBench.sv\n')
            (project / 'ecc.toml').write_text("""[design]
name = "MuxBench"
top = "MuxBench"
clock_port = "budget_clock"
frequency_mhz = 100.0
rtl = ["filelist.f"]
sdc = "timing.toml"

[flow]
preset = "syn_sta"
""" + technology(view, False, corner))
            invoke(ecc, project, 'version')
            invoke(ecc, project, 'check', '--plain')
            run(ecc, project)
            result = metrics(project)
            case['corners'][process] = result
            if not result['passed']:
                failed.append(f'{name}/{corner}')
            print(name, process, result, flush=True)
            (out / 'summary.json').write_text(json.dumps(info, indent=2) + '\n')
    if failed:
        sys.exit('ECC timing or electrical violations in ' + ', '.join(failed))


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        sys.exit(str(error))

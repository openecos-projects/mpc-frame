# CX55 top-level handoff

[中文说明](../cn/tapeout.md)

This integration flow exports logical inputs for the team's backend. Users still connect MacroTop, simulate with Verilator, and export RTL. Macro GDS, LEF, Lib, power, and layout data remain in the team backend and are not inputs to this framework.

## Commands

```sh
# Configure integration/assembly.json.
make integrate
make tapeout-export
make tapeout-export TAPEOUT_OUTPUT=dist/tapeout-rev2
```

Pass the same `ASSEMBLY=...` to both commands when using an external plan. After framework or process binding changes, maintainers run `make regression` and `make technology-test`.

Existing handoff directories are never overwritten. `technology-test` requires Icarus Verilog (`iverilog`, `vvp`) and Verilator 5.050; IVERILOG/VVP environment variables may select other tool locations. User RTL simulation continues to use Verilator. Technology tests exercise real UDP/MOS models, pad input/output/readback/release, empty slots, slot switching, ICG isolation, and standard-cell netlists. They also run a relocated export after deleting its original source tree.

## Bindings

FrameTop keeps clock, reset, and user_io[72:0]. Ordinary simulation uses logical pins. The top-level handoff enables `FRAME_CX55`:

| Boundary | Binding |
| --- | --- |
| clock | P65_1233_PWE, E=1, XC drives the internal clock, XOUT unconnected |
| reset and user_io[6:0] | P65_1233_PBMUX, OE=0, IE=1, input only |
| user_io[72:7] | P65_1233_PBMUX, OE from the selected macro, IE=1 for pad readback |
| Each design clock | ICGX1H7L with CK/E/ECK mapped to clock/enable/gated clock |

PBMUX uses CMOS input, the 8 mA setting DS1:DS0=10, and disables pulls and open drain. Payload input remains enabled during output to preserve the io_in readback contract. Macros remain direct FrameTop children. Supply connections, supply pads, and power rings are handled by the backend.

## Export

The default `dist/tapeout/` contains only logical sources, Verilog models, and constraints:

| Path | Purpose |
| --- | --- |
| synthesis.f | Frame synthesis sources; netlist macros use blackboxes, RTL fallbacks use RTL; process cells link to real backend libraries |
| simulation.f | Selected macro views and actual functional process models for UDP/MOS-capable simulators |
| elaboration.f | Exact process-cell port blackboxes for structural lint only; never functional simulation |
| rtl/, macros/ | Frame sources, direct instances, frozen macro interfaces and selected views |
| reference/ | Real slot 0 RTL and headers when enabled, without external flash/PSRAM device models |
| constraints/FrameTop.sdc | Configurable timing template |
| constraints/preserve_macros.tcl | Protect netlist macro instances after read/link and before compile; fail on missing instances |
| models/ | Functional simulation models, excluded from synthesis; original/ retains all three original 0110 models for provenance only |
| tapeout.lock.json | Slots, versions, cell names, dependency hashes and file SHA-256 hashes |
| provenance.json | Original model paths and SHA-256 hashes |

Paths are relative to the export. Use Verilator `-F`, or run Icarus `-f` from the export directory. For example: `verilator --lint-only --timing --timescale 1ns/1ps --top-module FrameTop -F dist/tapeout/elaboration.f`. The backend reads synthesis.f and associates macro timing/physical data for power integration, placement, routing, and signoff. Simulation models and elaboration-only blackboxes are not real technology libraries.

`make integrate` is the daily logical integration flow; its synthesis.f is an intermediate generic source list. Use `make tapeout-export` for the complete CX55 handoff, including actual reference sources instead of the lightweight slot 0 lint placeholder.

## Timing and model limits

The SDC starts with a 10 ns clock, 2 ns maximum input delay and 1 ns maximum output delay. Set `FRAME_CLOCK_PERIOD_NS`, `FRAME_INPUT_MAX_NS`, `FRAME_OUTPUT_MAX_NS`, `FRAME_IO_MIN_NS`, `FRAME_INPUT_TRANSITION_NS`, and `FRAME_OUTPUT_LOAD_PF` before sourcing to match the actual board contract. Input transition applies to clock, reset, and user_io. Timing follows the top-level clock through recognized library ICGs. Reset/CDC false paths are not inferred. Routine local regressions cover logic and structure; they do not run STA or physical signoff.

Only occupied slots instantiate ICGs. The team backend builds the downstream clock trees and reset distribution, sizes output drivers, and repairs short-path hold timing. Netlist load or slew violations alone do not justify adding pipeline stages or fixed buffer chains to user RTL. Analyze internal reset release from the controller's actual rising-edge path, not from testbench stimulus timing. Separate synthesis and STA prechecks do not replace CTS, routed parasitics, or complete IO/OE timing verification.

Team backend requirements:

- Check LEF pin directions against Liberty and Verilog. The team's current IO LEF declares PBMUX C/PAD and PWE XC/XOUT as INPUT; the correct directions are OUTPUT/INOUT and OUTPUT/OUTPUT. Incorrect directions affect CTS driver detection and buffer insertion. Apply corrections in a controlled backend library view with provenance, without changing RTL to accommodate incorrect directions.
- Protect the external nets between package ports and pads; repair buffering and drive strength on the core side. Map constant controls to real tie cells and repair their fanout. Exported one_/zero_ nets must have drivers.
- Check the backend tool's RC units, then reload exported netlists, SDC, and parasitics to verify timing and constraint coverage. Checking only the in-memory design misses export defects. Explain each unconstrained endpoint caused by disabled outputs or constants instead of hiding warnings globally.

The team backend maintains Liberty, LEF, parasitic parameters, and process corners, and checks them against the selected cell models. These physical and timing inputs are excluded from user configuration and logical exports.

The integration standard-cell library is **0110 H7CH/H7CL/H7CR**, named `cx55-h7c-0110`. All three original files are stored in `integration/technology/cx55/models/`. provenance.json records their paths and SHA-256 hashes; the original files remain unchanged.

This dependency sets `"functional": true`. The tool removes specify timing blocks from the functional view using syntax nodes, resolving pyslang incompatibilities with some vendor ifnone timing paths while preserving cell names, ports, gate logic, and UDPs. Only this explicit option tolerates the corresponding timing diagnostic; other syntax errors still fail. Identical shared UDPs are coalesced and conflicting definitions fail. Generated functional models are for logical validation, not timing signoff.

simulation.f uses `models/cx55-h7c-0110.sv`. This environment performs functional netlist simulation only; models/original/ is retained for provenance and excluded from simulation lists. Export verifies every original IO/cell model hash and checks that the configured functional library matches the recorded 0110 models. Library-local diagnostics cover implicit gate nets and timing notifiers without relaxing user RTL/netlist checks. Technology regression covers the H7CL flip-flop and ICG plus H7CR/H7CH combinational cells; it does not validate every library cell.

For another library, configure the corresponding integration Verilog dependency under a distinct name, update the frame binding/export configuration, and rerun validation. The independent User Kit repository excludes process models, top-level constraints, and this document.

The reference soc_pkg.sv is regenerated from the current config/memory.yml during export and written to reference/generated/ in the handoff, without requiring a prior simulation. Ordinary reference simulation writes it to integration/reference/build/generated/. Generated packages never overwrite source files.

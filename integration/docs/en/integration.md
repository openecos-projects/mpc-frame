# Developer netlist integration

[中文说明](../cn/integration.md)

Users submit the full RTL tar archive from the [User Kit](https://github.com/openecos-projects/mpc-user-kit). The integration team implements the frame and macros separately, coordinates names and merges layouts. Logical handoff covers RTL, signal netlists and validation records. User macro GDS, LEF and Liberty views stay with the backend team.

The macro contract is [`mpc109-v1`](io-map.md). Declare `io_in`, `io_out` and `io_oe` as `[108:0]` in RTL, benches and signal netlists. Tie unused output and enable bits low and size `test_io_oe` accordingly. Run `make export` in the Kit before producing the netlist.

For a format 3 RTL submission, the frame reads RTL sources, include paths and defines from `source/macro.json`. It expands the snapshot with `SYNTHESIS=1` and compares it against `rtl/design.sv`. If they differ, select the synthesis branch in the Kit, retest and export again. A standalone signal netlist needs no RTL snapshot.

RTL, benches and returned netlists must be self-contained. Preflight and assembly reject `$readmemh` and `$readmemb` because the package does not carry external initialization files. Use SystemVerilog constants or a `case` statement for ROM contents.

Each supplied test must exercise reset, keep all 109 bits of `dut.io_oe` low throughout reset and call `$finish` after the last successful check. Enabling an output during reset, omitting reset coverage or running out of events before completion fails the test for both RTL and returned netlists.

Declare `bit test_passed;` in the test top and set it to 1 after the last check, before `$finish;`. Macro RTL and returned netlists must not call `$finish`, `$finish_and_return`, `$stop` or `$exit`. The frame rebuilds format 3 tests without inheriting `rtl.defines.SYNTHESIS` and compares each expanded test with its archived copy. If the completion flag is missing or the tests differ, retest and export with the pinned Kit.

The frame also compares the netlist against its expansion with `SYNTHESIS=1`. If they differ, verify the intended signal netlist and set `"defines": {"SYNTHESIS": 1}` in the slot’s `netlist` object to match the user’s netlist check.

Maintain one `integration/assembly.json` with netlist paths, optional RTL exports, and slots. See `integration/assembly.example.json`:

```json
{
  "reference": true,
  "macros": [{
    "slot": 1,
    "netlist": "incoming/macro.v",
    "rtl_export": "exports/macro.tar"
  }]
}
```

Input paths are relative to this JSON and must stay within its directory. With the default configuration, the example inputs belong in integration/incoming/ and integration/exports/. Alternatively keep the plan in the delivery directory and pass `ASSEMBLY=/path/to/assembly.json` to each subsequent command.

```sh
make preflight
make integrate
make tapeout-export
# Use a plan in the delivery directory.
make preflight ASSEMBLY=/path/to/assembly.json
make integrate ASSEMBLY=/path/to/assembly.json
make tapeout-export ASSEMBLY=/path/to/assembly.json TAPEOUT_OUTPUT=dist/tapeout-rev2
```

`make preflight` checks submissions independently in temporary storage and reports slot, interface, selected view, UID revision and dependency issues together. Different projects may use the same `MacroTop`. Errors cause a nonzero exit. Netlists without tests produce a warning. Preflight skips combined elaboration, simulation and assembly generation.

`make integrate` resolves artifacts, checks joint definitions, lints a candidate assembly and runs the supplied boundary tests. Only a successful run replaces the assembly directory. On failure the previous assembly remains available. See `build/logs/` and `build/macro-tests/` for diagnostics. The input plan stays unchanged.

Before top-level lint, `make lint`, `make integrate` and `make tapeout-export` check each UID's selected RTL or signal netlist once for combinational feedback on individual pins. This also covers netlists supplied without a test archive. A one-way path from `io_in[2]` to `io_out[1]` is valid. A combinational path from `io_in[1]` back to the enabled output on pin 1 can fail lint even if the tests never activate that path. See `build/logs/lint-*/io-<UID>.log` for diagnostics.

The check uses elaborated input references to identify possible readback paths. Dynamic indices, whole-bus connections and unresolved selects keep all pins in the check.

| Field | Default and purpose |
| --- | --- |
| macros | Required; an empty list means no user macros |
| reference | Defaults to true, enabling the reference in slot 0 |
| format | Defaults to 1; usually omitted |
| slot | Required per macro; unique integer in 1..31 |
| netlist | A string for one file, or a sources/include_dirs/defines object |
| rtl_export | Optional original User Kit RTL tar; supplies UID, cell, description, dependencies, and tests |
| uid, cell | Omit with rtl_export; otherwise copy from the original artifact.json. Explicit values must match the export |
| view | Defaults to netlist when present, otherwise rtl. Set rtl for fallback debugging |
| describe | Optional; defaults to the RTL export description |
| dependencies | Optional additional libraries, combined with defaults and the RTL export dependencies |

Netlists without their original RTL package are supported:

```json
{
  "macros": [{
    "slot": 1,
    "uid": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "cell": "UartMacro",
    "netlist": {"sources": ["incoming/macro.v"], "include_dirs": ["incoming/include"]}
  }]
}
```

These entries explicitly report `STRUCTURAL CHECK ONLY`: interfaces and structure were checked, with no macro functional tests. With an RTL package, supplied tests run against its available RTL/netlist views. Repeated slots using one artifact are tested once. Coverage depends on those tests. For early RTL integration, omit netlist and supply only rtl_export; adding the netlist later selects it by default.

Repeated instances of one UID must use the same artifact and view. Authors keep `MacroTop`. Before combined elaboration the integration team coordinates cell names across RTL, tests, netlists, physical and timing views. Assembly checks definition conflicts and preserves hard-macro names. A paired RTL archive and netlist must agree on the top name.

RTL assembly isolates internal modules, interfaces and packages in the build copy, preserving top names and original archives. Submit format 3 archives of kind `rtl-export`. If the received and expected interfaces differ, check the ports and export again using the [pinned Kit](../../mk/common.mk).

External models live in `integration/libraries.json`, with paths relative to the integration repository. Its `default_dependencies` is `["ics55-9t-basic"]`, so individual macros need not repeat the 9T library. Register additional libraries and reference them in dependencies. RTL export dependencies are inherited automatically and must match the configured model hashes. Library names must be unique and libraries cannot redeclare the same cell. Change technology defaults in this shared configuration.

Generated files live in `build/assembly/`: FrameMacroInstances.svh directly instantiates macros; simulation.f contains selected views and functional models; synthesis.f uses blackbox boundaries for netlist macros; assembly.lock.json records resolved slots, versions, cells, views, reference firmware frequency, [shared PLL](pll.md) revision and library hashes automatically. Use file lists with `-F`; paths are relative to each list.

For debugging, `make assemble` only generates assembly files, `make lint` runs per-pin and top-level lint, `make assembly-test` tests the configured macros, and `make macro-test ARTIFACT=<full-digest>` tests a stored artifact. Use `make integrate` for daily work. Framework maintenance uses `make regression`. Process binding or handoff changes also require `make technology-test`.

Ordinary top-level lint uses a lightweight slot 0 reference placeholder. Run `make reference-test` for full reference simulation. Use `make tapeout-export` for the CX55 logical handoff with actual reference RTL, process IO, ICG, functional models, and constraint templates; see [CX55 handoff](tapeout.md).

build/macros/<digest>/ is a reproducible artifact store excluded from Git. Repeating identical inputs preserves revisions. Keep original netlists and optional RTL tar files in internal storage, commit assembly.json and libraries.json, and regenerate in new environments. Users develop designs in the separate User Kit repository, whose site documents their workflow. The public integration repository provides developer tools and documentation.

# Developer netlist integration

[中文说明](../cn/integration.md)

Users connect, simulate, and export RTL. After the team backend completes each macro, the integration layer accepts signal netlists and generates FrameTop. Macro GDS, LEF, Lib, and other physical data remain in the team backend for top-level implementation, outside this framework.

The macro contract is [`mpc73-v1`](io-map.md). Declare `io_in`, `io_out` and `io_oe` as `[72:0]` in RTL, benches and signal netlists. Tie unused output and enable bits low and size `test_io_oe` accordingly. Run `make check export` in the Kit before producing the netlist.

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
make integrate
make tapeout-export
# Use a plan in the delivery directory.
make integrate ASSEMBLY=/path/to/assembly.json
make tapeout-export ASSEMBLY=/path/to/assembly.json TAPEOUT_OUTPUT=dist/tapeout-rev2
```

`make integrate` validates interfaces, definition collisions, and dependencies, stores immutable artifacts, generates direct FrameTop instances and file lists, lints the top, and runs supplied boundary tests. It never rewrites assembly.json. Invalid inputs preserve the previous generated output; lint or test failures return an error with diagnostic logs.

| Field | Default and purpose |
| --- | --- |
| macros | Required; an empty list means no user macros |
| reference | Defaults to true, enabling the reference in slot 0 |
| format | Defaults to 1; usually omitted |
| slot | Required per macro; unique integer in 1..127 |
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

Different revisions or views of one UID cannot coexist. User exports preserve source names. Assign distinct hard-macro tops before backend work and keep them consistent across netlist and backend-managed physical/timing views. Flatten ordinary RTL hierarchy in synthesis; remaining submodules and blackboxes must avoid name conflicts. Integration checks tops, residual hierarchy, frame, and library definitions without renaming hard-macro netlists. Repeated instances of one macro are supported, and shared standard-cell libraries load once.

RTL fallback isolates internal modules/interfaces/packages only in integration build copies while preserving macro tops and original artifacts. Daily assembly and tapeout-export use the same build copies. New artifacts use format 3 without renames; format 2 remains readable with its old top and netlist names intact.

External models live in `integration/libraries.json`, with paths relative to the integration repository. Its `default_dependencies` is `["ics55-9t-basic"]`, so individual macros need not repeat the 9T library. Register additional libraries and reference them in dependencies. RTL export dependencies are inherited automatically and must match the configured model hashes. Library names must be unique and libraries cannot redeclare the same cell. Change technology defaults in this shared configuration.

Generated files live in `build/assembly/`: FrameMacroInstances.svh directly instantiates macros; simulation.f contains selected views and functional models; synthesis.f uses blackbox boundaries for netlist macros; assembly.lock.json records resolved slots, versions, cells, views, reference firmware frequency, [shared PLL](pll.md) revision and library hashes automatically. Use file lists with `-F`; paths are relative to each list.

For debugging, `make assemble` only generates assembly files, `make lint` generates and lints the top, `make assembly-test` tests the configured macros, and `make macro-test ARTIFACT=<full-digest>` tests a stored artifact. Use `make integrate` for daily work. Framework maintenance uses `make regression`; process binding or handoff changes also require `make technology-test`.

Ordinary top-level lint uses a lightweight slot 0 reference placeholder. Run `make reference-test` for full reference simulation. Use `make tapeout-export` for the CX55 logical handoff with actual reference RTL, process IO, ICG, functional models, and constraint templates; see [CX55 handoff](tapeout.md).

build/macros/<digest>/ is a reproducible artifact store excluded from Git. Repeating identical inputs preserves revisions. Keep original netlists and optional RTL tar files in internal storage, commit assembly.json and libraries.json, and regenerate in new environments. Users develop designs in the separate User Kit repository, whose site documents their workflow. The public integration repository provides developer tools and documentation.

# Implementing FrameTop with ECC

[中文说明](../cn/ecc.md)

Every assembly contains one [shared PLL](pll.md). `PLL_TIMING=32,0,3` is the default 100 MHz output constraint. `PLL_TIMING=bp` targets 25 MHz. `REFERENCE_PLL=1` configures firmware and simulation for slot 0. Dedicated pins or the [UART manager](control-plane.md) select the physical clock. Acceptance covers filled DEF with an abstract macro and excludes GDS.

The default [assembly](../../assembly.json) uses the slot 0 reference SoC with its clock gate, CDG pads and external memory interfaces. ECC reads the synthesis sources and process port declarations in the [CX55 handoff](tapeout.md). Simulation models and accelerated memory are excluded. RTL slots can synthesize with the frame. The runner rejects signal-only hard macros because their LEF, Liberty and GDS views are unbound.

After DRC, `make management-audit ECC_RUN=chip-drc` verifies 123 signal pads, port directions, wiring, slot clock gates, PLL and tool and source digests. The default assembly has only the reference SoC in slot 0.

After synthesis, run `make mapped-reference-test ECC_RUN=chip-drc`. The test checks isolation of empty slots and verifies the clock period and first flash read in four slot 0 configurations. While the manager is enabled and idle, `pll_en=1` and `pll_cfg=000` select 25 MHz bypass. With `pll_en=1`, setting `pll_cfg=100` selects the 250 MHz preset (`N,SELECT,OD` of `40,0,2`). UART also accepts `20,1,2` for 250 MHz. UART takeover selects 100 MHz and the hardware mask restores 50 MHz. These are functional simulations. Operating frequencies require separate timing verification.

## Environment

1. Run `make setup`. The validation environment uses Python 3.12.
2. Prepare the [ECOS installer CLI nightly](https://github.com/openecos-projects/ecos-installer/releases/tag/v0.1.0-nightly.20261222) and its OSS CAD Suite. Put `ecc` on PATH or set `ECC` to the executable. For an unpacked bundle set `CHIPCOMPILER_OSS_CAD_DIR`, `CHIPCOMPILER_ECC_SIZER_ROOT` and `CHIPCOMPILER_KEPLER_FORMAL_ROOT`. Make a CUDA device available to placement. Use both the `ecc version` log and the release's `ecos-manifest.toml` to identify the build.
3. Set `ICS55_PDK_ROOT` to [ICsprout55 mainline commit 525ac377](https://github.com/openecos-projects/icsprout55-pdk/tree/525ac37736bc43223259d853e20314f5bf60fe33). Install the BASIC NLDM and GDS releases for 9T SVT, LVT and HVT, and the CDG IO and PAD GDS files. The runner verifies [pinned inputs](../../backend/pdk.sha256) and release file hashes. Symlinks under each project's `process/` expose the RC files at ECC's expected paths and leave the PDK unchanged.
4. Keep local paths in environment variables or the ignored `.local/env.sh`. Run the following commands at the repository root.

## Management ROM

The chip contains one synchronous hard ROM at `u_manager/u_rom`. ECC needs the team's compiler views on a mounted shared filesystem. Set `ROM_COMPILER_URL` to the compiler service base URL without `/help`. The following commands send [control.romcode](../../management/control.romcode) to that service, generate or reuse a read-only directory keyed by configuration and contents, and store its path in `.local/management-rom.path`.

```sh
make management-rom-setup
make management-rom-compiler-test
```

To use existing views, point `ICS55_ROM_ROOT` to the directory containing `generation.json` and run the second command. This variable takes precedence over the saved path. The test checks the firmware with RISC-V GNU binutils, reads every word with the portable, compiler core and full compiler models, and runs the manager with the full model. After synthesis, `mapped-reference-test` uses the full model and firmware from the same ECC snapshot.

The `ics55_ecos_rom_256x32_m8_b1` macro uses one bank, an 8:1 column mux and a ringless layout. ECC stages verified LEF, GDS, simulation and five-corner Liberty inputs under `build/ecc/<ECC_RUN>/rom/` and records tool versions and firmware and file hashes in `inputs.json`. `MAX/WCL/TYP/MIN/ML` use SS 125 °C, SS −40 °C, TT 25 °C, FF −40 °C and FF 125 °C at 1.08, 1.08, 1.20, 1.32 and 1.32 V respectively. The board clock stays at 50 MHz. Recheck dimensions, [macro placement](../../backend/frame.toml), supply access and timing after regeneration. Keep compiler directories and ECC projects within authorized environments.

## Check the floorplan

```sh
make ecc-floorplan ECC_RUN=chip-fp
```

ECC stops at `post_floorplan`. The default run name is `reference-floorplan`. The check verifies the PLL and ROM instances and signal pins, open PLL supplies, the IO core power connection report and the absence of floating stripe warnings. For the ECC CX55 DEF format it checks each horizontal VDD and VSS stripe on RDL for a same-net via center on the segment. The result in `floorplan-summary.json` includes DEF and log digests. Routing, full power connectivity and DRC need separate checks.

`make ecc-synth` and `make ecc-floorplan` require post-synthesis setup and hold paths and finite worst slack. Missing timing reports fail the check. Negative slack remains visible for diagnosis. Review clock propagation beyond the mux by mode and inspect electrical violations before claiming closure.

## Repair high fanout before placement

```sh
make ecc-preplace ECC_RUN=chip-pre
```

Start a fresh project to run synthesis through ECC Sizer's `preplace` stage. The default run name is `reference-preplace`. Sizer repairs high fanout before standard-cell placement. The runner retains `floorplan-summary.json` and records instance changes, output hashes and a second RDL contact check in `preplace-summary.json`. It rejects fixed placement changes, instance removals and changed supply stripe counts. Recheck transitions, capacitance and timing after routing with parasitics.

## Run through DRC

The slot 0 reference uses a 50 MHz board clock and a 100 MHz PLL output constraint. The default placement density is 0.55. The [legalization settings](../../backend/frame.toml) reserve three placement sites on one side of standard cells for pin access. `ECC_PLACEMENT_DENSITY` changes only the placement density. Check routing and the filled layout again after any change to the assembly or physical parameters.

```sh
make ecc-drc ECC_RUN=chip-drc REFERENCE_PLL=1 PLL_TIMING=32,0,3
make ecc-status ECC_RUN=chip-drc
make ecc-audit ECC_RUN=chip-drc
make management-audit ECC_RUN=chip-drc
make mapped-reference-test ECC_RUN=chip-drc
```

`make ecc-drc` creates an independent project named `reference-drc` by default. Pass `ASSEMBLY` and `LIBRARIES` as needed. ECC runs from synthesis through the built-in DRC on the filled DEF. After an interruption, `make ecc-resume ECC_RUN=chip-drc` continues the same range. Specify the original run name for status and resume. Use a new name after input changes. This range ends at DRC and omits the subsequent signoff commands.

ECC runs through filler first. The wrapper records the filler attempt and hashes of its DEF and Verilog in `drc-inputs.json` before ECC continues to LVS and DRC. Resume checks these inputs. Start a fresh run if checks already ran without a capture. Acceptance requires active net connectivity, zero routing violations, matching entity counts and no signal, VDD or VSS opens or shorts. It checks both input requests, attempt IDs, detailed reports and the `quality.lvs.clean` and `quality.drc.clean` gates. The audit checks one placed PLL, its signal pins and the supply contract in the handoff. Six PLL supply pins are open pending power integration and revalidation. See [PLL coverage](pll.md) for the abstract macro.

On success `build/ecc/chip-drc/drc-summary.json` records the evidence with `input_binding=precheck`. Run `make ecc-audit` for read-only verification. For archived DEF checks, set `ECC_ARCHIVED_SUMMARY` to a trusted existing summary. Set `ECC_WORKSPACE` for a direct fork of impl. These audits use `archived_def` and can check the historical DEF hash and surviving reports. They cannot establish a pre-check netlist digest retroactively.

Zero violations covers only the rules ECC applied to the filled DEF. The GDS merge check verifies file integrity. This result excludes independent GDS rule checks, density, antenna checks, post-route STA, EMIR and foundry signoff.

## Other run scopes

```sh
make ecc-check
make ecc-synth
make ecc-backend ECC_RUN=chip01
make ecc-status ECC_RUN=chip01
make ecc-signoff ECC_RUN=chip01
```

The first three commands create independent projects. Check and synthesis default to `reference-check` and `reference-synth`. Implementation and its queries default to `reference`. Choose a fresh `ECC_RUN` for changed inputs or repeat runs to preserve previous evidence. Override `ASSEMBLY` and `LIBRARIES` as needed. Synthesis stops after the synthesis step. Implementation uses `rtl2gds`. To resume after interruption, run `make ecc-resume ECC_RUN=chip01`. It checks ECC and PDK inputs and reuses the existing snapshot and stage range. Use `ecc param set ... --workspace impl` in the project for parameter changes.

Full `ecc-backend` runs and their resumes collect status, the checklist and ECC signoff separately once a workspace exists. A blocked implementation still records all available diagnostics. Any failure returns a nonzero result and the original error is reported first. Synthesis-only runs omit physical signoff. Each project under `build/ecc/<ECC_RUN>/` contains `ecc.toml`, `filelist.f`, `handoff/tapeout.lock.json`, `inputs.json` and numbered logs. Python prepares inputs, records the configuration and invokes ECC with a short private temporary directory. Inspect the run directly from its project.

```sh
cd build/ecc/chip01
ecc status --workspace impl --plain
ecc report checklist --workspace impl --json
ecc signoff check --workspace impl --plain
```

## Constraints and scope

- The [timing inputs](../../backend/timing.toml) specify a 50 MHz board clock, input delays of 2 ns maximum and −0.1 ns minimum, output delays of 1 ns maximum and −0.1 ns minimum, and a 0.2 ns input transition. ECC supplies loads and clock uncertainty. No manually added reset or CDC exceptions apply. CKOUT1 is an independent clock root with a default 10 ns period. ECC uses its own constraints, independent of the handoff SDC.
- The [physical configuration](../../backend/frame.toml) reserves 140 µm horizontally and 140.4 µm vertically for the [IO ring](../../backend/io.json) with 16% target core utilization. The RTL clock gate remains explicit. Excluding additional CKGT mapping avoids automatic single-sink domains that fail CTS. ECC fixes the PLL at (195.8, 154.8) µm in MX orientation near the lower left in every assembly. This leaves room for RDL ground contacts on the left while maintaining MET3 clearance from MET4 vias. Recheck connectivity and DRC on the filled DEF for each new design.
- The mainline PFILL2 LEF spans 2 µm with POC on only 1 µm at one edge. The IO filler list uses PFILL1 for those gaps and keeps PVDDPOC and a separate POC net.
- The default `ECC_OPT=diff_opt` runs ECC post-placement optimization, diff_sizing, CTS and legalization. In IO-cell mode, external ports lack separate routing shapes in the DEF. Post-CTS Sizer stops on the clock port with GRT-0042. This configuration omits `timing_optimization` and its setup, hold and electrical repairs. Reproduce the Sizer path with `make ecc-backend ECC_OPT=timing_optimization ECC_RUN=sizer01`.
- Synthesis maps at SS 1.08 V, 125 °C. The post-route plan pairs both SS temperatures with Cworst and RCworst, TT at 25 °C with TYPICAL, and both FF temperatures with Cbest and RCbest. The two temperatures are −40 °C and 125 °C. IO supplies are 2.97, 3.30 and 3.63 V respectively. This gives nine analysis combinations. Use ECC power_analysis and emir for whole-chip power and grid results.
- Inspect `impl/home/flow.json`, the step `log/`, `feature/`, `report/` directories and ECC signoff gates. Router violation counts, GDS merge, LVS, DRC, antenna, equivalence and extracted timing are separate checks. Limit conclusions to completed checks on the recorded inputs. Record failures, missing steps, uncovered rules and unavailable models. Foundry signoff is outside this scope.

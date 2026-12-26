#!/usr/bin/env python3
"""Private macro integration from one explicit assembly plan."""
from __future__ import annotations

import argparse
import fcntl
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

import pll
import management
import bootrom
from frame_io import IO_WIDTH, SLOT_COUNT, occupancy
from mpc_macro.macro_contract import (ARTIFACT_FORMAT, INTERFACE, UID, IDENTIFIER, MacroError, child, fields, read_json,
                            namespace, owned_name, object_digest, source_group, valid_owned_name, write_json)
from mpc_macro.macro_package import seal, unpack, verify
from mpc_macro import macro_contract, svtools
from mpc_macro.svtools import check_test_dut, declarations, emit, interface, netlist_text, parse_text
from mpc_macro.simulation import io_lint_args, run, simulate
from ics55 import model_text

SHA = re.compile(r"[0-9a-f]{64}\Z")


class LibrarySet(dict):
    """Normalized models plus the technology defaults for new macro entries."""
    def __init__(self, defaults=()):
        super().__init__()
        self.defaults = tuple(defaults)


def libraries(root: Path, config: Path) -> LibrarySet:
    if INTERFACE != "mpc109-v1" or ARTIFACT_FORMAT != 3:
        raise MacroError(f"installed User Kit provides {INTERFACE} format {ARTIFACT_FORMAT}, "
                         "expected mpc109-v1 format 3. Run make setup to install the pinned Kit.")
    if not hasattr(svtools, "test_group") or not hasattr(macro_contract, "validate_tests"):
        raise MacroError("installed User Kit lacks boundary and view validation. Run make setup.")
    if not hasattr(svtools, "check_source_tasks") or not hasattr(svtools, "io_read_mask"):
        raise MacroError("installed User Kit lacks memory and pad checks. Run make setup.")
    raw = read_json(config)
    fields(raw, {"libraries", "default_dependencies"}, {"libraries"}, "libraries")
    if not isinstance(raw["libraries"], list):
        raise MacroError("libraries must be a list")
    defaults = raw.get("default_dependencies", [])
    if (not isinstance(defaults, list) or any(not isinstance(name, str) for name in defaults)
            or len(set(defaults)) != len(defaults)):
        raise MacroError("default_dependencies must be a list of unique library names")
    result = LibrarySet(defaults)
    for item in raw["libraries"]:
        fields(item, {"name", "sources", "include_dirs", "defines", "functional"}, {"name", "sources"}, "library")
        name = item["name"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_.-]+", name) or name in result:
            raise MacroError("invalid or duplicate library name")
        group = source_group(root, {k: v for k, v in item.items() if k not in {"name", "functional"}}, name)
        text = model_text(root, {"name": name, "functional": item.get("functional", False), **group})
        import hashlib
        result[name] = (hashlib.sha256(text.encode()).hexdigest(), text)
    if any(name not in result for name in defaults):
        raise MacroError("default_dependencies references an unconfigured library")
    return result


def validate(directory: Path, available: dict) -> tuple[dict, dict]:
    meta = verify(directory)
    selected = {}
    for dependency in meta["dependencies"]:
        name = dependency["name"]
        if name not in available or available[name][0] != dependency["sha256"]:
            raise MacroError(f"missing or mismatched external library: {name}")
        selected[name] = available[name]
    texts = [item[1] for item in selected.values()]
    for view, relative in meta["views"].items():
        text = child(directory, relative).read_text(encoding="utf-8")
        own = declarations(parse_text(text))
        if meta['format'] == 2 and any(not valid_owned_name(meta, name) for name in own):
            raise MacroError(f"{view} contains definitions outside its frozen UID namespace")
        if meta["cell"] not in own:
            raise MacroError(f"{view} does not define the declared macro cell")
        interface(text, meta["cell"], texts)
        # Reject mismatched tests even when only assembling or exporting a handoff.
        for test in meta["tests"]:
            tb = child(directory, test["source"]).read_text(encoding="utf-8")
            check_test_dut(tb, test["top"], meta["cell"], [text, *texts])
    return meta, selected


def stage_macro(source_root: Path, entry: dict, staging: Path, available: dict) -> dict:
    """Accept signal netlists directly; an RTL export supplies optional tests/fallback."""
    allowed = {"slot", "uid", "describe", "cell", "netlist", "dependencies", "rtl_export", "view"}
    fields(entry, allowed, {"slot"}, "assembly macro")
    if "netlist" not in entry and "rtl_export" not in entry:
        raise MacroError("assembly macro requires netlist or rtl_export")
    if not isinstance(entry.get("describe", ""), str):
        raise MacroError("assembly describe must be a string")
    extra = entry.get("dependencies", [])
    if (not isinstance(extra, list) or any(not isinstance(name, str) for name in extra)
            or len(set(extra)) != len(extra) or any(name not in available for name in extra)):
        raise MacroError("assembly dependencies must be unique configured library names")
    names = set(getattr(available, "defaults", ())) | set(extra)
    staging.mkdir(parents=True)
    if "rtl_export" in entry:
        with tempfile.TemporaryDirectory(prefix=".rtl-source-", dir=staging.parent) as temp:
            export = Path(temp) / "export"
            metadata = unpack(child(source_root, entry["rtl_export"]), export)
            if metadata["kind"] != "rtl-export":
                raise MacroError("rtl_export must reference a User Kit RTL export")
            if metadata["format"] == 3:
                # Recheck the archived sources before dropping the editable
                # snapshot. This also catches submissions made by older tools.
                snapshot = child(export, "source", directory=True)
                manifest = read_json(child(snapshot, "macro.json"))
                group = source_group(snapshot, manifest.get("rtl"), "source RTL")
                rtl = child(export, metadata["views"]["rtl"]).read_text(encoding="utf-8")
                svtools.check_synthesis_view(snapshot, group, rtl)
                # A previous preprocessing pass may have removed guarded assertions.
                # Rebuild the tests without SYNTHESIS using only the source snapshot.
                macro_contract.validate_tests(snapshot, manifest.get("tests"))
                rebuilt = svtools.normalized_tests(snapshot, {**manifest, "rtl": group},
                                                   list(declarations(parse_text(rtl))))
                supplied = [{"name": test["name"], "top": test["top"],
                             "text": child(export, test["source"]).read_text(encoding="utf-8")}
                            for test in metadata["tests"]]
                if supplied != rebuilt:
                    raise MacroError("boundary tests differ from source snapshot without SYNTHESIS. "
                                     "Run make export with the pinned User Kit.")
            for key in ("uid", "cell"):
                if key in entry and entry[key] != metadata[key]:
                    raise MacroError(f"assembly {key} does not match the RTL export")
            for dep in metadata["dependencies"]:
                if dep["name"] not in available or dep["sha256"] != available[dep["name"]][0]:
                    raise MacroError(f"missing or mismatched external library: {dep['name']}")
                names.add(dep["name"])
            # Integration owns only logical views and tests, not the user's source tree.
            shutil.copytree(export / "rtl", staging / "rtl")
            shutil.copytree(export / "tests", staging / "tests")
    else:
        fields(entry, allowed, {"slot", "uid", "cell", "netlist"}, "assembly macro")
        metadata = {"uid": entry["uid"], "cell": entry["cell"],
                    "interface": INTERFACE, "views": {}, "rtl_sha256": None, "tests": []}
    if (not isinstance(metadata["uid"], str) or not UID.fullmatch(metadata["uid"])
            or not isinstance(metadata["cell"], str) or not IDENTIFIER.fullmatch(metadata["cell"])):
        raise MacroError("assembly requires a valid UID and the actual macro cell name")
    views = dict(metadata["views"])
    if "netlist" in entry:
        group = entry["netlist"]
        if isinstance(group, str):
            group = {"sources": [group]}
        group = source_group(source_root, group, "assembly netlist")
        text = netlist_text(source_root, group, metadata["cell"],
                            [available[name][1] for name in sorted(names)])
        (staging / "netlist").mkdir()
        (staging / "netlist/design.v").write_text(text, encoding="utf-8")
        views["netlist"] = "netlist/design.v"
    meta = seal(staging, {
        **{key: metadata[key] for key in ("uid", "cell", "interface", "rtl_sha256", "tests")},
        "describe": entry.get("describe", metadata.get("describe", "")),
        "format": ARTIFACT_FORMAT, "kind": "netlist-import" if "netlist" in views else "rtl-export",
        "views": views,
        "dependencies": [{"name": name, "sha256": available[name][0]} for name in sorted(names)],
    })
    validate(staging, available)
    return meta


def read_plan(manifest: Path) -> dict:
    config = read_json(manifest)
    fields(config, {"format", "reference", "macros"}, {"macros"}, "assembly")
    config.setdefault("format", 1)
    config.setdefault("reference", True)
    if (type(config["format"]) is not int or config["format"] != 1
            or type(config["reference"]) is not bool or not isinstance(config["macros"], list)):
        raise MacroError("invalid assembly format, reference or macros")
    return config


def slot_view(entry: dict) -> tuple[int, str]:
    if (not isinstance(entry, dict) or type(entry.get("slot")) is not int
            or not 1 <= entry["slot"] < SLOT_COUNT):
        raise MacroError("assembly slots must be unique integers in 1..31")
    view = entry.get("view", "netlist" if "netlist" in entry else "rtl")
    if view not in ("rtl", "netlist"):
        raise MacroError("assembly view must be rtl or netlist")
    return entry["slot"], view


def source_key(entry: dict) -> str:
    return object_digest({k: v for k, v in entry.items() if k not in {"slot", "view"}})


def preflight(manifest: Path, available: dict, *, reference_pll=False) -> bool:
    """Inspect independent submissions before the team assigns final cell names."""
    manifest = manifest.resolve()
    config = read_plan(manifest)
    reference_hz(config, reference_pll)
    cache, slots, revisions = {}, {}, {}
    rows = []
    with tempfile.TemporaryDirectory(prefix="mpc-preflight-") as temp:
        for index, entry in enumerate(config["macros"], start=1):
            row = {"label": f"Entry {index}", "cell": "-", "errors": [], "warning": ""}
            rows.append(row)
            try:
                slot, view = slot_view(entry)
                row["label"] = f"Slot {slot:03d}"
                slots.setdefault(slot, []).append(row)
                key = source_key(entry)
                if key not in cache:
                    cache[key] = stage_macro(manifest.parent, entry, Path(temp) / str(index), available)
                meta = cache[key]
                row["cell"] = meta["cell"]
                if view not in meta["views"]:
                    raise MacroError(f"requested {view} view is absent")
                revision = (meta["content_sha256"], view)
                revisions.setdefault(meta["uid"], {}).setdefault(revision, []).append(row)
                if not meta["tests"]:
                    row["warning"] = "STRUCTURAL CHECK ONLY"
            except (ValueError, OSError, tarfile.TarError, EOFError) as exc:
                row["errors"].append(str(exc))
    for group in slots.values():
        if len(group) > 1:
            for row in group:
                row["errors"].append("duplicate slot")
    for uid, variants in revisions.items():
        if len(variants) > 1:
            for group in variants.values():
                for row in group:
                    row["errors"].append(f"mixed revisions or views of UID {uid}")
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for row in rows:
        status = "FAIL" if row["errors"] else "WARN" if row["warning"] else "PASS"
        counts[status] += 1
        detail = " | ".join(row["errors"]) or row["warning"]
        print(f"{row['label']:<10} {row['cell']:<20} {status} {detail}".rstrip())
    print(f"Preflight: {len(rows)} entries, passed={counts['PASS']}, warnings={counts['WARN']}, "
          f"failed={counts['FAIL']}. No simulation or combined elaboration.")
    return not counts["FAIL"]


def assembly(root: Path, manifest: Path, available: dict) -> tuple[dict, list, dict]:
    """Resolve the one human-owned assembly plan without ever rewriting it."""
    manifest = manifest.resolve()
    config = read_plan(manifest)
    selections = [slot_view(entry) for entry in config["macros"]]
    if len({slot for slot, _ in selections}) != len(selections):
        raise MacroError("assembly slots must be unique integers in 1..31")
    store = root / "build/macros"
    store.mkdir(parents=True, exist_ok=True)
    result = {"format": 1, "reference": config["reference"], "slots": []}
    cache = {}
    with tempfile.TemporaryDirectory(prefix=".batch-", dir=store) as temp:
        pending = []
        for entry, (slot, view) in zip(config["macros"], selections, strict=True):
            key = source_key(entry)
            if key not in cache:
                staging = Path(temp) / str(entry["slot"])
                cache[key] = stage_macro(manifest.parent, entry, staging, available)
                pending.append((staging, cache[key]))
            meta = cache[key]
            identifier = meta["content_sha256"]
            result["slots"].append({"slot": slot, "artifact": identifier, "view": view})
        result["slots"].sort(key=lambda item: item["slot"])
        for staging, meta in pending:
            target = store / meta["content_sha256"]
            if target.exists():
                if verify(target) != meta:
                    raise MacroError("existing artifact differs from incoming content")
            else:
                staging.rename(target)
        resolved = validate_assembly(root, result, available)
    return resolved


def validate_assembly(root: Path, config: dict, available: dict) -> tuple[dict, list, dict]:
    fields(config, {"format", "reference", "slots"}, {"format", "reference", "slots"}, "assembly")
    if type(config["format"]) is not int or config["format"] != 1 or type(config["reference"]) is not bool:
        raise MacroError("unsupported assembly format or invalid reference flag")
    if not isinstance(config["slots"], list):
        raise MacroError("slots must be a list")
    occupied, revisions, used, entries, validated = set(), {}, {}, [], {}
    for entry in config["slots"]:
        fields(entry, {"slot", "artifact", "view"}, {"slot", "artifact", "view"}, "slot")
        slot, identifier, view = entry["slot"], entry["artifact"], entry["view"]
        if type(slot) is not int or not 1 <= slot < SLOT_COUNT or slot in occupied:
            raise MacroError("slots must be unique integers in 1..31; slot 0 is reserved")
        if not isinstance(identifier, str) or not SHA.fullmatch(identifier):
            raise MacroError("artifact must be its full content SHA-256")
        if not isinstance(view, str) or view not in {"rtl", "netlist"}:
            raise MacroError("slot view must be rtl or netlist")
        directory = child(root, f"build/macros/{identifier}", directory=True)
        if identifier not in validated:
            validated[identifier] = validate(directory, available)
        meta, deps = validated[identifier]
        if meta["content_sha256"] != identifier:
            raise MacroError("artifact directory does not match its content digest")
        if view not in meta["views"]:
            raise MacroError(f"slot {slot}: requested {view} view is absent")
        revision = (identifier, view)
        if meta["uid"] in revisions and revisions[meta["uid"]] != revision:
            raise MacroError("one assembly cannot mix revisions or views of the same macro UID")
        revisions[meta["uid"]] = revision
        occupied.add(slot)
        used.update(deps)
        entries.append({**entry, "cell": meta["cell"], "uid": meta["uid"], "metadata": meta,
                        "directory": directory})
    # External libraries share one namespace; duplicate definitions are never silently overridden.
    names = set()
    for _, text in used.values():
        declared = set(declarations(parse_text(text), allow_udp=True))
        if names & declared:
            raise MacroError(f"duplicate external library definitions: {sorted(names & declared)}")
        names.update(declared)
    check_assembly_names(entries, names, [text for _, text in used.values()])
    return config, sorted(entries, key=lambda entry: entry["slot"]), used


FRAME_NAMES = {bootrom.CELL, "FrameTop", "FramePllControl", "FramePllSim", "PLL_TOP", "FrameClockGate", "FrameDesignControl", "DesignIoMux",
               "ReferenceDesign0", "FrameInputPad", "FrameClockPad", "FrameBidirectionalPad"} | set(management.RTL) | management.cpu()[0]


def assembly_text(entry: dict) -> str:
    """Isolate only internal RTL definitions in a private build copy.

    Hard-macro views and every macro top retain the backend's actual cell names.
    """
    text = (entry['directory'] / entry['metadata']['views'][entry['view']]).read_text()
    if entry['view'] != 'rtl':
        return text
    tree = parse_text(text)
    renames = {name: owned_name(namespace(entry), name) for name in declarations(tree)
               if name != entry['cell']}
    if len(set(renames.values())) != len(renames) or entry['cell'] in renames.values():
        raise MacroError('internal RTL name collision; rename the conflicting source definition')
    return emit(tree, renames)


def check_assembly_names(entries: list[dict], external_names: set[str], library_models: list[str]) -> None:
    if FRAME_NAMES & external_names:
        raise MacroError(f'frame/library definition collision: {sorted(FRAME_NAMES & external_names)}')
    owners = {name: 'frame or external library' for name in FRAME_NAMES | external_names}
    seen = set()
    for entry in entries:
        if entry['artifact'] in seen:
            continue
        seen.add(entry['artifact'])
        text = assembly_text(entry)
        for name in declarations(parse_text(text)):
            if name in owners:
                raise MacroError(f"definition collision: {name} in slot {entry['slot']} and {owners[name]}; "
                                 "check the integration names and remaining netlist hierarchy")
            owners[name] = f"slot {entry['slot']}"
        if entry['view'] == 'rtl':
            interface(text, entry['cell'], library_models)


def reference_hz(config, reference_pll):
    if reference_pll and not config["reference"]:
        raise MacroError("REFERENCE_PLL=1 requires the reference SoC in slot zero")
    return (100000000 if reference_pll else 50000000) if config["reference"] else None


def check_output_ownership(output: Path) -> None:
    """Only replace a known assembly. Reject foreign files even below pll/."""
    if output.is_symlink():
        raise MacroError("assembly output must not be a symlink")
    if not output.exists() or (output.is_dir() and not any(output.iterdir())):
        return
    lock = output / "assembly.lock.json"
    if lock.is_symlink() or not lock.is_file():
        raise MacroError("assembly output contains files not owned by assembly generation")
    meta = read_json(lock)
    if (meta.get("format") != 1 or meta.get("interface") != INTERFACE
            or not isinstance(meta.get("slots"), list) or not isinstance(meta.get("libraries"), dict)):
        raise MacroError(f"unrecognized assembly lock: {lock}. Choose a new ASSEMBLY_OUTPUT "
                         "or move the existing output directory before regenerating it.")
    owned = {"assembly.lock.json", "FrameMacroInstances.svh", "FrameMgmtCpu.sv", "PLL_TOP.sv",
             "simulation.f", "synthesis.f", "pll/README.md", "pll/" + pll.MODEL}
    if "rom" in meta.get("management", {}):
        owned.update([bootrom.MODEL, bootrom.STUB])
    owned.update(f"library-{i}.sv" for i in range(len(meta["libraries"])))
    for slot in meta["slots"]:
        if (not isinstance(slot, dict) or slot.get("view") not in ("rtl", "netlist")
                or not UID.fullmatch(str(slot.get("uid")))):
            raise MacroError(f"invalid slot in assembly lock: {lock}")
        prefix = "rtl" if slot["view"] == "rtl" else "blackbox"
        owned.add(f"{prefix}-{slot['uid']}.sv")
    for path in output.rglob("*"):
        name = path.relative_to(output).as_posix()
        if not path.is_symlink():
            if path.is_dir() and name in {"pll", "pll/verilog"}:
                continue
            if path.is_file() and name in owned:
                continue
        raise MacroError(f"file not owned by assembly generation: {path}")


def check_input_overlap(manifest: Path, output: Path) -> None:
    """A generated file may itself have been reused as an active input."""
    base = manifest.resolve().parent
    if not output.is_relative_to(base):
        return

    def check(path):
        if path.resolve().is_relative_to(output):
            raise MacroError(f"assembly output contains an active input: {path}")

    for entry in read_plan(manifest)["macros"]:
        slot_view(entry)
        if "rtl_export" in entry:
            check(child(base, entry["rtl_export"]))
        if "netlist" in entry:
            group = entry["netlist"]
            if isinstance(group, str):
                group = {"sources": [group]}
            group = source_group(base, group, "assembly netlist")
            for source in group["sources"]:
                check(child(base, source))
            manager = svtools.parse_group(base, group).sourceManager
            for buffer in manager.getAllBuffers():
                path = Path(manager.getFullPath(buffer))
                if path.is_absolute():
                    check(path)


def generate(root: Path, manifest: Path, output: Path, available: dict, *, resolved=None,
             reference_pll=False, check_candidate=None) -> tuple:
    if output.is_symlink():
        raise MacroError("assembly output must not be a symlink")
    output = output.resolve()
    build = (root / "build").resolve()
    if output == build or not output.is_relative_to(build):
        raise MacroError("assembly output must be a child of build/")
    store = (build / 'macros').resolve()
    if output == store or output.is_relative_to(store) or store.is_relative_to(output):
        raise MacroError('assembly output must not overlap the macro artifact store')
    if manifest.resolve().is_relative_to(output):
        raise MacroError('assembly output must not contain its input configuration')
    check_output_ownership(output)
    check_input_overlap(manifest, output)
    resolved = resolved if resolved is not None else assembly(root, manifest, available)
    config, entries, used = resolved
    firmware_hz = reference_hz(config, reference_pll)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".assembly-", dir=output.parent) as temp:
        staging = Path(temp)
        occupied = {entry["slot"] for entry in entries}
        if config["reference"]:
            occupied.add(0)
        lines = ["// Generated private assembly; macro instances are direct children of FrameTop.",
                 f"localparam logic [DESIGN_COUNT-1:0] DESIGN_PRESENT = {occupancy(occupied)};",
                 "assign design_present = DESIGN_PRESENT;"]
        if config["reference"]:
            lines += ["ReferenceDesign0 u_reference (.clock(design_clock[0]), .reset(design_reset[0]),",
                      "  .io_in(payload_in), .io_out(designs_io_out[0]), .io_oe(designs_io_oe[0]));"]
        for entry in entries:
            slot = entry["slot"]
            lines += [f"{entry['cell']} u_macro_{slot} (.clock(design_clock[{slot}]), .reset(design_reset[{slot}]),",
                      f"  .io_in(payload_in), .io_out(designs_io_out[{slot}]), .io_oe(designs_io_oe[{slot}]));"]
        for slot in range(SLOT_COUNT):
            if slot not in occupied:
                lines += [f"assign designs_io_out[{slot}] = '0; assign designs_io_oe[{slot}] = '0;"]
        (staging / "FrameMacroInstances.svh").write_text("\n".join(lines) + "\n")
        def relative(path):
            value = Path(os.path.relpath(path, output)).as_posix()
            if any(ch.isspace() for ch in value):
                raise MacroError("assembly paths cannot contain whitespace")
            return value
        common = ["+incdir+."] + [relative(root / name) for name in (
            "integration/rtl/FrameClockGate.sv", "integration/rtl/FrameDesignControl.sv", "integration/rtl/DesignIoMux.sv")]
        if config["reference"]:
            common.append(relative(root / "integration/rtl/ReferenceDesign0.sv"))
        try:
            bundle = pll.verify(pll.source())
        except ValueError as error:
            raise MacroError(str(error)) from error
        (staging / 'FrameMgmtCpu.sv').write_text(management.cpu()[1])
        common.append('FrameMgmtCpu.sv')
        common.extend(relative(root / f'integration/rtl/{name}.sv') for name in management.RTL)
        common.append(relative(root / "integration/rtl/FramePllControl.sv"))
        bootrom.render(staging)
        sim, synth = [*common, bootrom.MODEL], [*common, bootrom.STUB]
        # Keep the original simulation model next to the generated file list.
        # Include the upstream notice and verify the bytes after copying.
        (staging / "pll/verilog").mkdir(parents=True)
        for view in ("README.md", pll.MODEL):
            shutil.copy2(bundle / view, staging / "pll" / view)
        pll.verify(staging / "pll", ("README.md", pll.MODEL))
        sim.extend(["pll/" + pll.MODEL, relative(root / "integration/rtl/FramePllSim.sv")])
        stub = (bundle / "verilog/PLL_TOP.blackbox.v").read_text()
        (staging / "PLL_TOP.sv").write_text("(* blackbox *) " + stub)
        synth += ["+define+SYNTHESIS", "PLL_TOP.sv"]
        for index, (_, text) in enumerate(sorted(used.values())):
            name = f"library-{index}.sv"
            (staging / name).write_text(text)
            sim.append(name)
        # Gate netlists are simulation/link views. Synthesis sees preserved hard-macro blackboxes.
        seen = set()
        for entry in entries:
            key = entry["artifact"]
            if key in seen:
                continue
            seen.add(key)
            path = entry["directory"] / entry["metadata"]["views"][entry["view"]]
            if entry["view"] == "rtl":
                name = f"rtl-{entry['uid']}.sv"
                (staging / name).write_text(assembly_text(entry))
                sim.append(name)
                synth.append(name)
            else:
                sim.append(relative(path))
                name = f"blackbox-{entry['uid']}.sv"
                (staging / name).write_text(f"(* blackbox *) module {entry['cell']} (\n"
                    f"input wire clock, reset, input wire [{IO_WIDTH-1}:0] io_in,\n"
                    f"output wire [{IO_WIDTH-1}:0] io_out, io_oe); endmodule\n")
                synth.append(name)
        for name, sources in (("simulation.f", sim), ("synthesis.f", synth)):
            (staging / name).write_text("\n".join(sources + [relative(root / "integration/rtl/FrameTop.sv")]) + "\n")
        # Staging and output are siblings, so -F paths work both before and after publication.
        validation = check_candidate(staging, resolved) if check_candidate else {"lint": "not_run", "artifacts": {}}
        write_json(staging / "assembly.lock.json", {
            "validation": validation, "management": management.CONTRACT,
            "format": 1, "interface": INTERFACE, "reference": config["reference"], "reference_hz": firmware_hz, "pll": pll.COMMIT,
            "libraries": {name: sha for name, (sha, _) in used.items()},
            "slots": [{k: v for k, v in entry.items() if k not in {"directory", "metadata"}} | {
                "views": {view: str((entry["directory"] / path).relative_to(root))
                          for view, path in entry["metadata"]["views"].items()}} for entry in entries],
        })
        # All validation succeeds before replacing previous generated inputs.
        with output.with_name(output.name + ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            # Recheck under the publication lock after potentially long tests.
            check_output_ownership(output)
            expected = {p.relative_to(staging) for p in staging.rglob("*") if p.is_file()}
            current = {p.relative_to(output) for p in output.rglob("*") if p.is_file()}
            if (expected == current and all((output / name).read_bytes() == (staging / name).read_bytes()
                                            for name in expected)):
                print(f"Assembly unchanged: {output}")
                return resolved
            previous = output.with_name(output.name + ".previous")
            if previous.exists():
                raise MacroError(f"stale generation backup requires inspection: {previous}")
            if output.exists():
                output.rename(previous)
            try:
                staging.rename(output)
            except BaseException:
                if previous.exists():
                    previous.rename(output)
                raise
            shutil.rmtree(previous, ignore_errors=True)
    print(f"Generated {len(entries)} macro slots: {output}")
    return resolved


def verify_tests(root: Path, identifier: str, available: dict, verilator: str, timeout: int) -> bool:
    if not SHA.fullmatch(identifier):
        raise MacroError("artifact must be a full SHA-256")
    directory = child(root, f"build/macros/{identifier}", directory=True)
    meta, selected = validate(directory, available)
    if not meta["tests"]:
        print(f"STRUCTURAL CHECK ONLY: {identifier}; no boundary tests supplied")
        return False
    prepared = root / "build/macro-tests" / identifier / "prepared"
    prepared.mkdir(parents=True, exist_ok=True)
    # Concurrent integration and export can share an artifact's simulator build tree.
    with (prepared.parent / "test.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        run_views(directory, prepared, meta, selected, verilator, timeout)
    return True


def run_views(directory, prepared, meta, selected, verilator, timeout):
    deps = []
    for index, (name, (sha, text)) in enumerate(sorted(selected.items())):
        path = prepared / f"library-{index}.sv"
        path.write_text(text)
        deps.append({"name": name, "sha256": sha, "local_source": str(path)})
    for test in meta["tests"]:
        shutil.copy2(directory / test["source"], prepared / f"test-{test['name']}.sv")
    state = {**meta, "dependencies": deps}
    for view, path in meta["views"].items():
        shutil.copy2(directory / path, prepared / ("design.sv" if view == "rtl" else "netlist.sv"))
        simulate(prepared.parent, state, prepared, verilator=verilator, timeout=timeout, view=view)


def verify_assembly_tests(root: Path, manifest: Path, available: dict, verilator: str, timeout: int,
                          *, resolved=None) -> dict:
    _, entries, _ = resolved if resolved is not None else assembly(root, manifest, available)
    results = {}
    tested = 0
    for identifier, meta in {e["artifact"]: e["metadata"] for e in entries}.items():
        ran = verify_tests(root, identifier, available, verilator, timeout)
        tested += int(ran)
        results[identifier] = {
            "status": "passed" if ran else "structural_only",
            "views_tested": sorted(meta["views"]) if ran else [],
            "tests": [t["name"] for t in meta["tests"]],
        }
    print(f"Assembly validation: {tested} tested artifacts; {len(results) - tested} structural checks only")
    return results


def lint_candidate(root, candidate, entries, verilator, timeout):
    support = Path(__file__).resolve().parents[1]
    controls = support / 'tests/control'
    common = [verilator, '--lint-only', '--timing', '--timescale', '1ns/1ps', '--Wall',
              '-Wno-UNUSEDSIGNAL', '-Wno-UNUSEDPARAM', '-Wno-DECLFILENAME']
    common += ['--sched-zero-delay', '-Wno-PROCASSINIT', str(support / 'reference/dv/verilator/pll.vlt')]
    files = ['-F', str(candidate / 'simulation.f')]
    # Keep diagnostics even when a rejected candidate is discarded.
    logs = root / 'build/logs'
    logs.mkdir(parents=True, exist_ok=True)
    logs = Path(tempfile.mkdtemp(prefix='lint-', dir=logs))
    # Each UID has exactly one selected view. Lint that view, including bare
    # netlists, before applying the packed-bus exceptions to FrameTop alone.
    models = sorted(candidate.glob('library-*.sv'))
    by_uid = {entry['uid']: entry for entry in entries}
    for uid, entry in by_uid.items():
        if entry['view'] == 'rtl':
            source = candidate / f'rtl-{uid}.sv'
        else:
            source = entry['directory'] / entry['metadata']['views']['netlist']
        args = io_lint_args(entry['cell'], source, models)
        run([*common, *args, *files], root, logs / f'io-{uid}.log', timeout)
    run([*common, str(controls / 'frame_io.vlt'), '--top-module', 'FrameTop', *files],
        root, logs / 'lint.log', timeout)


def integrate(root: Path, manifest: Path, output: Path, available: dict, verilator: str, timeout: int,
              *, reference_pll=False, lint_only=False, resolved=None) -> None:
    def check_candidate(candidate, inputs):
        try:
            tool = subprocess.run([verilator, '--version'], capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise MacroError('Verilator version query timed out') from exc
        if tool.returncode or not tool.stdout.strip():
            raise MacroError('cannot determine Verilator version')
        lint_candidate(root, candidate, inputs[1], verilator, timeout)
        results = {} if lint_only else verify_assembly_tests(
            root, manifest, available, verilator, timeout, resolved=inputs)
        return {"lint": "passed", "verilator": tool.stdout.splitlines()[0], "artifacts": results}

    generate(root, manifest, output, available, resolved=resolved, reference_pll=reference_pll,
             check_candidate=check_candidate)
    if not lint_only:
        print(f'INTEGRATION PASS: {output}')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--libraries", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("preflight")
    inspect.add_argument("--assembly", type=Path)
    inspect.add_argument("--reference-pll", action="store_true")
    gen = sub.add_parser("generate")
    gen.add_argument("--reference-pll", action="store_true")
    gen.add_argument("--assembly", type=Path)
    gen.add_argument("--output", type=Path)
    combined = sub.add_parser("integrate")
    combined.add_argument("--lint-only", action="store_true")
    combined.add_argument("--reference-pll", action="store_true")
    combined.add_argument("--assembly", type=Path)
    combined.add_argument("--output", type=Path)
    combined.add_argument("--verilator", default="verilator")
    combined.add_argument("--timeout", type=int, default=180)
    test = sub.add_parser("test")
    test.add_argument("artifact")
    test.add_argument("--verilator", default="verilator")
    test.add_argument("--timeout", type=int, default=180)
    selected = sub.add_parser("test-assembly")
    selected.add_argument("--assembly", type=Path)
    selected.add_argument("--verilator", default="verilator")
    selected.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        available = libraries(root, args.libraries or root / "integration/libraries.json")
        if args.command == "preflight":
            return 0 if preflight(args.assembly or root / "integration/assembly.json", available,
                                  reference_pll=args.reference_pll) else 1
        if args.command == "generate":
            generate(root, args.assembly or root / "integration/assembly.json",
                     args.output or root / "build/assembly", available, reference_pll=args.reference_pll)
        else:
            if args.timeout <= 0:
                raise MacroError("timeout must be positive")
            if args.command == "integrate":
                integrate(root, args.assembly or root / "integration/assembly.json",
                          args.output or root / "build/assembly", available, args.verilator, args.timeout,
                          reference_pll=args.reference_pll, lint_only=args.lint_only)
            elif args.command == "test":
                verify_tests(root, args.artifact, available, args.verilator, args.timeout)
            else:
                verify_assembly_tests(root, args.assembly or root / "integration/assembly.json",
                                      available, args.verilator, args.timeout)
    except (MacroError, OSError, tarfile.TarError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

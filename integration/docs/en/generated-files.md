# Generated file management

[中文说明](../cn/generated-files.md)

Source, delivery inputs, rebuildable caches, and exports have separate locations. Never keep the only copy of an input or a delivery inside build.

| Location | Contents | make clean |
| --- | --- | --- |
| integration/, scripts/ | Source, tests, tools, configuration, docs, and process models | Preserve |
| integration/incoming/, integration/exports/ | External netlists and original RTL packages, backed by internal storage | Preserve; excluded from Git |
| build/assembly/, build/macros/ | Direct instances, file lists, locks, and normalized macro caches | Remove; rebuild from assembly.json and inputs |
| Other build/ directories | Test binaries, waves, logs, intermediate data | Remove |
| integration/reference/build/ | Reference software, simulation, and generated soc_pkg.sv | Remove |
| dist/tapeout/ | Default logical handoff | Preserve |
| .venv/, .tools/ | Installed dependencies and toolchains | Preserve |
| Source-tree __pycache__/ | Python bytecode caches | Remove without following directory symlinks |

```sh
make clean-dry-run
make clean
# Regenerate only what is needed.
make integrate
```

Stop simulations, exports, builds before cleaning. Archive validation logs outside the repository when needed. Cleanup uses fixed directory lists and never runs git clean. It preserves macro inputs, configuration, user UIDs, process models, prebuilt bootroms, and exports. A symlink target is unlinked without following it; a symlink parent causes cleanup to fail before deletion.

Default delivery outputs live in dist. tapeout-export never overwrites an existing directory; select `TAPEOUT_OUTPUT=dist/tapeout-rev2` for another revision. Custom outputs under build are temporary; use dist for releases. Cleanup rejects handoffs identified by tapeout.lock.json directly inside a build child directory; move those handoffs to dist or an external archive first.

Macro caches live in build/macros and can be rebuilt from assembly.json and the original netlist/RTL inputs with make integrate. .gitignore excludes generated directories and external input directories.

Keep `ASSEMBLY_OUTPUT` under build and separate from build/macros. Start with an empty directory. An existing assembly may contain only the outputs identified by its lock. Checks run before generation and again at publication. Extra files, directories and symlinks block replacement. Keep the manifest, original tar archives, netlists and headers outside the output tree. Do not reuse generated files as assembly inputs.


Make entry points set PYTHONDONTWRITEBYTECODE=1 to avoid source-tree bytecode caches. Direct Python commands or compileall may still create caches, removable with clean.

## Commit checks

Run `make source-tree-check` after `git add -A`. It inspects the Git index even if a staged file has been removed from disk. Tracked files matching ignore rules and files added with git add -f are also rejected. Keep build/dist, nested build directories, tool installations, waves, logs, handoff metadata, physical backend outputs, and temporary files out of commits. CI runs the same check.

The two fixed images `integration/reference/sw/bootrom/hello/retrosoc_fw.bin` and `integration/reference/sw/bootrom/uart_poll/uart_poll.bin` are archived inputs allowed at exact paths. The regression builds firmware from source. Third-party RTL, original ICsprout55 models, and IP manuals are also inputs. Other generated firmware belongs in integration/reference/build/.

# Generated file management

[中文说明](../cn/generated-files.md)

Source, delivery inputs, rebuildable caches, and exports have separate locations. Never keep the only copy of an input or a delivery inside build.

| Location | Contents | make clean |
| --- | --- | --- |
| user-kit/, integration/, scripts/ | Source, tests, tools, configuration, docs, and process models | Preserve |
| integration/incoming/, integration/exports/ | External netlists and original RTL packages, backed by internal storage | Preserve; excluded from Git |
| build/assembly/, build/macros/ | Direct instances, file lists, locks, and normalized macro caches | Remove; rebuild from assembly.json and inputs |
| Other build/ directories | Test binaries, waves, logs, documentation site, intermediate data | Remove |
| integration/reference/build/ | Reference software, simulation, and generated soc_pkg.sv | Remove |
| user-kit/build/ | Local user template simulation outputs | Remove |
| dist/tapeout/, dist/user-kit/ | Default logical handoff and public User Kit export | Preserve |
| user-kit/dist/ | User RTL revision directories and tar archives | Preserve |
| .venv/, .tools/, node_modules/ | Installed dependencies and toolchains | Preserve |
| Source-tree __pycache__/ | Python bytecode caches | Remove without following directory symlinks |

```sh
make clean-dry-run
make clean
# Regenerate only what is needed.
make integrate
make docs-site-build
```

Stop simulations, exports, builds, and documentation previews before cleaning. Archive validation logs outside the repository when needed. Cleanup uses fixed directory lists and never runs git clean. It preserves macro inputs, configuration, user UIDs, process models, prebuilt bootroms, and exports. A symlink target is unlinked without following it; a symlink parent causes cleanup to fail before deletion.

Default delivery outputs live in dist. tapeout-export never overwrites an existing directory; select `TAPEOUT_OUTPUT=dist/tapeout-rev2` for another revision. export-user-kit refreshes a clean publication copy at dist/user-kit; do not use it as a long-term user development checkout. Custom outputs under build are temporary; use dist for releases. Cleanup rejects handoffs identified by tapeout.lock.json directly inside a build child directory; move those handoffs to dist or an external archive first.

Macro caches live in build/macros and can be rebuilt from assembly.json and the original netlist/RTL inputs with make integrate. .gitignore excludes generated directories and external input directories.

Custom `ASSEMBLY_OUTPUT` directories must be separate from build/macros and must not contain the input configuration. A new destination must be empty. An existing nonempty destination may only be updated if it contains an assembly.lock.json from assembly generation, protecting caches and input files from replacement.

User Kit publication copies and documentation sites likewise update only recognizable outputs of their own generator. They reject unrelated nonempty directories, macro caches, and existing handoffs. A complete staged result replaces the output; publication failure preserves the previous version. Concurrent generation into the same output reports an error and can be retried after completion. Public document paths must stay inside the allowlisted locale roots, including when resolving symlinks.

Make entry points set PYTHONDONTWRITEBYTECODE=1 to avoid source-tree bytecode caches. Direct Python commands or compileall may still create caches, removable with clean. The standalone User Kit also provides clean-dry-run and clean, removing only its build and script/test caches while preserving macro.json and dist.

## Commit checks

Run `make source-tree-check` after `git add -A`. It inspects the Git index even if a staged file has been removed from disk. Tracked files matching ignore rules and files added with git add -f are also rejected. Keep build/dist, nested build directories, tool installations, waves, logs, handoff metadata, physical backend outputs, and temporary files out of commits. CI and the User Kit publication workflow run the same check.

The two fixed images `integration/reference/sw/bootrom/hello/retrosoc_fw.bin` and `integration/reference/sw/bootrom/uart_poll/uart_poll.bin` are regression inputs referenced by tests.json and allowed at exact paths. Third-party RTL, original 0110 models, and IP manuals are also inputs. Other generated firmware belongs in integration/reference/build/.

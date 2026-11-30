# mpc-frame private integration workspace

[中文说明](README.md)

This repository maintains chip-level integration of multiple macros. Users receive a separately exported **User Kit**, connect and simulate their design, and export RTL for the team's backend tools. The private layer imports macro signal netlists in batches and generates FrameTop. Physical data stays in the team's top-level backend flow, outside this framework.

```sh
make setup
make export-user-kit
# Edit integration/assembly.json.
make integrate
make tapeout-export
```

```text
user-kit/                 Public standalone single-macro project
  rtl/ tests/ scripts/    User RTL, tests, and tools
  docs/cn/ docs/en/       Public interface, simulation, and RTL export docs
integration/              Private integration implementation
  rtl/                    FrameTop, clock/reset, IO mux, reference adapter
  scripts/ mk/            Integration, assembly, and regression entry points
  tests/                  Contract tests, top tests, and fixtures
  reference/              Complete reference SoC project
  technology/cx55/         Private IO/cell models, provenance, and timing template
  docs/cn/ docs/en/       Private integration, maintenance, acceptance docs
  assembly.json           Single plan: inputs, slots, optional views
  assembly.example.json   Minimal input example
  libraries.json          External library configuration
scripts/                  Repository maintenance, kit export, and CI tools
  config/user-kit.json    Single allowlist for exports and public pages
  docs-site/              Public site theme and build dependencies
build/                    Rebuildable caches, macros, logs, and docs preview (ignored by Git)
dist/                     Handoffs and public kit exports (ignored by Git, preserved by clean)
```

The root `Makefile` is the single maintainer entry; users run `user-kit/Makefile`. Run `make` for help; `make clean-dry-run` previews cleanup; `make clean` clears build, reference/user build directories, and Python caches while retaining dist, inputs, source, and installed tools. Before committing, run `git add -A` and `make source-tree-check` to check the index for build outputs and local inputs.

Adapt the user design once at the default `MacroTop` interface. RTL exports preserve module, interface, and package names. Before backend work, choose a unique macro top and update RTL, tests, and macro.json.top together. The private layer isolates internal definitions only in RTL fallback copies; macro tops and final netlists retain their backend names.

[Generated files](integration/docs/en/generated-files.md) · [Private integration](integration/docs/en/integration.md) · [CX55 handoff](integration/docs/en/tapeout.md) · [RTL export](user-kit/docs/en/macro-export.md) · [Verification](integration/docs/en/verification.md) · [Publication](integration/docs/en/maintainer-release.md)

Limit integration repository access to the team; users obtain public contents through the separate User Kit repository. After configuring the separate target repository and publication credential, relevant main pushes publish automatically after CI validation; PRs only validate.

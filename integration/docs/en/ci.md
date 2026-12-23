# Maintainer CI

[中文说明](../cn/ci.md)

The automated baseline is Python 3.12, pyslang 12.2.0, and Verilator 5.050. The integration workspace also installs PyYAML for reference configuration and handoff generation; make setup includes it.

- source-check: indexed generated-file checks, contract/package tests, bilingual documentation and relative links, and diff validation.
- frame-regression: boundary tests for the current assembly's macros, core control, IO contention, public RTL export workflow, namespace collisions, RTL/netlist integration, and all 127 user slots; also installs Icarus Verilog and tests real ICS55 v2 models and relocated handoffs.
- reference-regression: complete reference tests, additionally requiring a RISC-V toolchain.

The independent [mpc-user-kit repository](https://github.com/openecos-projects/mpc-user-kit) runs User Kit CI and Documentation Pages. The former checks unit tests and initialization, simulation, waves, RTL export, and cleanup in a temporary project. The latter builds bilingual user docs, validates PRs without deployment, and deploys main updates to the [user documentation site](https://openecos-projects.github.io/mpc-user-kit/). The integration repository runs only the three jobs above and does not copy or publish User Kit.

Use `make integrate` for daily macro integration. For framework maintenance, run `make regression-fast` or `make regression`; also run `make technology-test` after changing process bindings or backend export logic. Diagnose individual reference cases with `REFERENCE_TEST=boot`, `REFERENCE_TIMEOUT=600`, and `TRACE=1`.

source-check must pass directly in a fresh clone without generating build first. Handoff tests use separate system temporary directories and clean them up after each test.

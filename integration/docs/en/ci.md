# Maintainer CI

[中文说明](../cn/ci.md)

The automated baseline is Python 3.12, pyslang 12.2.0, and Verilator 5.050. The private workspace also installs PyYAML for reference configuration and handoff generation; make setup includes it.

- source-check: indexed generated-file checks, contract/package tests, bilingual documentation and relative links, and diff validation.
- frame-regression: boundary tests for the current assembly's macros, core control, IO contention, public RTL export workflow, namespace collisions, RTL/netlist integration, and all 127 user slots; also installs Icarus Verilog and tests real CX55 models and relocated handoffs.
- reference-regression: complete reference tests, additionally requiring a RISC-V toolchain.
- User Kit: isolated workflow verification, clean allowlisted export, and optional publication to a separate repository.
- Documentation Pages: user-layer pages only, with no private framework components in the site theme.

Use `make integrate` for daily macro integration. For framework maintenance, run `make regression-fast` or `make regression`; also run `make technology-test` after changing process bindings or backend export logic. Diagnose individual reference cases with `REFERENCE_TEST=boot`, `REFERENCE_TIMEOUT=600`, and `TRACE=1`.

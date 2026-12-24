# Maintainer CI

[中文说明](../cn/ci.md)

The automated baseline is Python 3.12, pyslang 12.2.0, and Verilator 5.050. The integration workspace also installs PyYAML for reference configuration and handoff generation; make setup includes it.

- `source-check` checks the Git index, bilingual documents, links and diffs.
- `frame-regression` runs `make regression-fast` (including contract tests), process model tests and `make pll-test kit-test`. One pinned template export exercises direct, BP and multiplier modes, repeated slots, handoff of all 20 configuration pins, RTL feedback rejection on bits 1 and 72 and sharing with the reference design. Netlist tests allow a one-way path between pins and check that integration and export reject conditional feedback with or without an RTL archive.
- `reference-regression` uses the RISC-V toolchain to test firmware on board and 100 MHz PLL clocks. It also runs `make reference-kit-test REFERENCE_PLL=1` with the pinned template in inactive slot 42 to check board UART and GPIO stimulus to slot 0.

The independent [mpc-user-kit repository](https://github.com/openecos-projects/mpc-user-kit) runs User Kit CI and Documentation Pages. The former checks unit tests and initialization, simulation, waves, RTL export, and cleanup in a temporary project. The latter builds bilingual user docs, validates PRs without deployment, and deploys main updates to the [user documentation site](https://openecos-projects.github.io/mpc-user-kit/). The integration repository runs only the three jobs above and does not copy or publish User Kit.

Use `make integrate` for daily macro integration. For framework maintenance, run `make regression-fast` or `make regression`; also run `make technology-test` after changing process bindings or backend export logic. Diagnose individual reference cases with `REFERENCE_TEST=boot`, `REFERENCE_TIMEOUT=600`, and `TRACE=1`.

source-check must pass directly in a fresh clone without generating build first. Handoff tests use separate system temporary directories and clean them up after each test.

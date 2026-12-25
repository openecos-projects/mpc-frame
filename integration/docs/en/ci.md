# Maintainer CI

[中文说明](../cn/ci.md)

The automated baseline is Python 3.12, pyslang 12.2.0, and Verilator 5.050. The integration workspace also installs PyYAML for reference configuration and handoff generation; make setup includes it.

- `source-check` checks the Git index, bilingual documents, links and diffs.
- `frame-regression` runs `make regression-fast` (including contract tests), process model tests and `make pll-test kit-test`. One pinned template export exercises direct, BP and multiplier modes, repeated slots, dedicated configuration inputs, UART takeover and hardware fallback, RTL feedback rejection on bits 1 and 72 and sharing with the reference design. Netlist tests allow a one-way path between pins and check that integration and export reject conditional feedback with or without an RTL archive. CI sets `USER_PAD_UART_TICKS=64` for `pll-test` and `kit-test` to accelerate the serial link in the user pad fixture only. Local runs default to 434 board clocks per bit. The `management-test` takeover, timeout and mask tests always use 434 clocks per bit. Both modes keep the 50 MHz board clock, PLL profiles, startup sequence and checks unchanged.
- `reference-regression` runs `make management-rom-check` with the RISC-V toolchain and tests the 50 MHz and 100 MHz firmware on the reference-only assembly in slot 0.

The independent [mpc-user-kit repository](https://github.com/openecos-projects/mpc-user-kit) runs User Kit CI and Documentation Pages. The former checks unit tests and initialization, simulation, waves, RTL export, and cleanup in a temporary project. The latter builds bilingual user docs, validates PRs without deployment, and deploys main updates to the [user documentation site](https://openecos-projects.github.io/mpc-user-kit/). The integration repository runs only the three jobs above and does not copy or publish User Kit.

Use `make integrate` for daily macro integration. For framework maintenance, run `make regression-fast` or `make regression`; also run `make technology-test` after changing process bindings or backend export logic. Diagnose individual reference cases with `REFERENCE_TEST=boot`, `REFERENCE_TIMEOUT=600`, and `TRACE=1`.

source-check must pass directly in a fresh clone without generating build first. Handoff tests use separate system temporary directories and clean them up after each test.

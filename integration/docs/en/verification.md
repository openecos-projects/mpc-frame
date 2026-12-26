# Verification workflow

[中文说明](../cn/verification.md)

Users submit the complete RTL archive with the template top `MacroTop`. The integration team implements the frame and each macro independently and manages physical views and layout merging.

| Coverage | Acceptance entry |
| --- | --- |
| Batch preflight, independent submissions with the same top, slot errors and UID conflicts | manifest-test |
| Rejection of failing netlists during assembly and export, structural-only handoff labels | technology-test |
| Five-port boundary, namespace isolation, parameter checks, UTF-8 and stable library paths | manifest-test |
| Public RTL export compatibility with integration | macro-e2e-test, kit-test |
| Optional netlist tests, one input plan, generated output preserved on invalid inputs | manifest-test, macro-e2e-test |
| Optional RTL reuse and explicit structural-only results without tests | manifest-test, integrate |
| Shared internal names, sparse slots and two test macros repeated across 31 user slots | macro-e2e-test |
| Interface port isolation, failed-input rollback, and output protection | manifest-test, macro-e2e-test |
| Clock/reset/IO and reference boot/UART/GPIO/PSRAM | regression |
| Reference-only slot 0, UART takeover, pin fallback and first XIP command after synthesis | reference-test, technology-test, mapped-reference-test |
| [109-bit IO](io-map.md), dedicated slot and PLL inputs, frozen selection, feedback and contention | kit-test, user-pll-test, io-contention-test |
| [Shared PLL, dedicated clock pins, IO ownership, clock modes and clock loss](pll.md) | pll-preset-test, user-pll-test, pll-test, kit-test, regression |
| [UART management, priority, watchdog, hardware mask and host protocol](control-plane.md) | management-rom-check, management-test, technology-test |
| [Management ROM](ecc.md) image, 256 synchronous reads, stalls, original compiler model and mapped netlist | management-rom-check, management-rom-test, management-core-test, management-rom-compiler-test, mapped-reference-test |
| Four-state ICsprout55 pads, gates, mux, PSRAM decode and first XIP command | technology-test |
| [FrameTop synthesis, implementation and quality checks](ecc.md) | ecc-check, ecc-synth, ecc-drc, ecc-audit, ecc-backend, ecc-status, ecc-resume, ecc-signoff |
| [Five-corner selector evaluation](mux-ppa.md) | mux-ppa |
| Developer bilingual documentation and source index | docs-check, source-tree-check |

Users maintain only macro.json without repeating defaults. Integration keeps inputs, slots, and optional views in assembly.json and technology defaults in libraries.json. make integrate generates, lints, and tests the selected macros; full framework regression is a maintenance entry. artifact.json, prepared.json, assembly.lock.json, and tapeout.lock.json are generated outputs.

Stage changes, then run `make source-tree-check` before committing. It reads the Git index and rejects generated directories, caches, exports, test logs, local environments, and external macro inputs, including files staged with `git add -f`. The source check allows archived boot images at exact paths.

The local and CI baseline is Python 3.12, pyslang 12.2.0, and Verilator 5.050. Regression logs go to build/logs/ and build/reference-logs/. Archive long-term evidence outside the repository.

The independent User Kit CI validates template initialization, waves, RTL export, concurrency recovery, and the documentation site. Validate both repositories when updating the shared tool dependency.

Technology tests use Icarus Verilog 12.0 or a 14.0 development build, selected with `IVERILOG` and `VVP`. Reference firmware needs RISC-V GCC. See [reference simulation](../../reference/docs/verilator.en.md).

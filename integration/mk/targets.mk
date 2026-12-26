INTEGRATION_TOOL := $(FRAME_ROOT)/integration/scripts/integrate.py
ASSEMBLY ?= $(FRAME_ROOT)/integration/assembly.json
LIBRARIES ?= $(FRAME_ROOT)/integration/libraries.json
ASSEMBLY_OUTPUT ?= $(FRAME_ROOT)/build/assembly
export FRAME_ASSEMBLY_DIR := $(abspath $(ASSEMBLY_OUTPUT))
REFERENCE_ROOT := $(FRAME_ROOT)/integration/reference
REFERENCE_SIM_DIR := $(REFERENCE_ROOT)/dv/verilator
REFERENCE_FRAME_FILELIST := $(REFERENCE_ROOT)/hw/filelist/frame.f
ifeq ($(origin REFERENCE_IMAGE),undefined)
REFERENCE_IMAGE := $(REFERENCE_ROOT)/build/sw/mpc-soc/hello/hello.bin
.PHONY: reference-hello
reference-hello:
	$(MAKE) -C $(REFERENCE_ROOT)/sw APP=hello DRIVERS=sys_uart
reference-sim: reference-hello
endif
REGRESSION_TOOL := $(FRAME_ROOT)/integration/scripts/run_regression.py
CONTROL_TEST_DIR := $(FRAME_ROOT)/build/control-test
CONTENTION_TEST_DIR := $(FRAME_ROOT)/build/contention-test
TAPEOUT_OUTPUT ?= $(FRAME_ROOT)/dist/tapeout
INTEGRATE = $(PYTHON) $(INTEGRATION_TOOL) --root $(FRAME_ROOT) --libraries $(LIBRARIES)

.PHONY: help setup integrate assemble assembly-test macro-test lint manifest-test macro-e2e-test tapeout-export technology-test regression-fast regression control-test io-contention-test reference-verilate reference-sim reference-test source-tree-check docs-check clean clean-dry-run

help:
	@printf '%s\n' 'Developer integration workspace; edit integration/assembly.json.' '  preflight [ASSEMBLY=...] | integrate [ASSEMBLY=...] | tapeout-export [TAPEOUT_OUTPUT=...]' 'Debug: assemble | lint | assembly-test | macro-test ARTIFACT=...' 'Maintenance: setup | source-tree-check | regression | technology-test | docs-check' '  ECC_RUN=NAME make ecc-check | ecc-synth | ecc-floorplan | ecc-preplace | ecc-drc | ecc-audit | ecc-backend | ecc-status | ecc-resume | ecc-signoff' '  make management-rom-check | management-rom-test | management-test | management-audit | mapped-reference-test' '  make management-rom-setup ROM_COMPILER_URL=... | management-rom-compiler-test' '  make pll-setup | pll-test | kit-test | regression REFERENCE_PLL=1 | ecc-drc PLL_TIMING=32,0,3 ECC_RUN=pll' '  make mux-ppa [MUX_LABEL=NAME]' 'Cleanup: clean-dry-run | clean (keeps dist/ and input files)'
# Older Git versions can fail on pip's filtered clone of a shallow file:// repo.
# In that case give pip the committed tree without reading local edits.
setup:
	python3 -m venv .venv
	@set -eu; \
	repo="$(KIT_REPO)"; tools="$(MACRO_TOOLS)"; \
	if [[ "$$repo" == file://* && "$$tools" == "git+$$repo@$(KIT_COMMIT)" ]] && \
	   [[ "$$(git -C "$${repo#file://}" rev-parse --is-shallow-repository)" == true ]]; then \
		tmp=$$(mktemp -d); trap 'rm -rf "$$tmp"' EXIT; \
		tools="$$tmp/mpc-user-kit-$(KIT_COMMIT).tar.gz"; \
		git -C "$${repo#file://}" archive --prefix=mpc-user-kit/ --format=tar.gz "$(KIT_COMMIT)" > "$$tools"; \
	fi; \
	.venv/bin/python -m pip install --force-reinstall -r requirements.txt "$$tools"
	$(MAKE) pll-setup
.PHONY: preflight
preflight:
	$(INTEGRATE) preflight $(PLL_OPTION) --assembly "$(ASSEMBLY)"
integrate lint:
	$(INTEGRATE) integrate $(if $(filter lint,$@),--lint-only) $(PLL_OPTION) --assembly $(ASSEMBLY) --output $(ASSEMBLY_OUTPUT) --verilator "$(VERILATOR)"
macro-test:
	@test -n "$(ARTIFACT)" || (echo 'ARTIFACT is required'; exit 2)
	$(INTEGRATE) test "$(ARTIFACT)" --verilator "$(VERILATOR)"
assemble:
	$(INTEGRATE) generate $(PLL_OPTION) --assembly $(ASSEMBLY) --output $(ASSEMBLY_OUTPUT)
assembly-test:
	$(INTEGRATE) test-assembly --assembly $(ASSEMBLY) --verilator "$(VERILATOR)"
manifest-test:
	$(PYTHON) -m unittest discover -s integration/tests/macros -p 'test_*.py'
macro-e2e-test:
	$(PYTHON) integration/scripts/test_macro_flow.py --verilator "$(VERILATOR)"
tapeout-export:
	$(PYTHON) integration/scripts/export_tapeout.py --root $(FRAME_ROOT) --assembly $(ASSEMBLY) --libraries $(LIBRARIES) --output $(TAPEOUT_OUTPUT) $(PLL_OPTION)
technology-test:
	$(PYTHON) integration/scripts/test_technology.py --verilator "$(VERILATOR)"
regression-fast:
	$(PYTHON) $(REGRESSION_TOOL) --root $(FRAME_ROOT) regression --mode fast
regression:
	$(PYTHON) $(REGRESSION_TOOL) --root $(FRAME_ROOT) regression --mode full

control-test:
	@mkdir -p $(CONTROL_TEST_DIR)
	@$(VERILATOR) --binary --timing --assert --Wall \
		-Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM -Wno-DECLFILENAME \
		-Wno-BLKSEQ $(VERILATOR_PROCASSINIT_FLAG) \
		--Mdir $(CONTROL_TEST_DIR) --top-module FrameControlTb \
		integration/rtl/FrameClockGate.sv integration/rtl/FrameDesignControl.sv integration/rtl/DesignIoMux.sv \
		integration/tests/control/FrameControlTb.sv
	@$(CONTROL_TEST_DIR)/VFrameControlTb

io-contention-test: pll-verify management-cpu
	@mkdir -p $(CONTENTION_TEST_DIR)
	@$(VERILATOR) --binary --timing --assert --Wall \
		-Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM -Wno-DECLFILENAME \
		-Wno-BLKSEQ $(VERILATOR_PROCASSINIT_FLAG) \
		--Mdir $(CONTENTION_TEST_DIR) --top-module FrameIoContentionTb \
		integration/rtl/FrameClockGate.sv integration/rtl/FrameDesignControl.sv integration/rtl/DesignIoMux.sv \
		--timescale 1ns/1ps --sched-zero-delay integration/reference/dv/verilator/pll.vlt \
		integration/rtl/FramePllControl.sv "$(ICS55_PLL_ROOT)/verilog/PLL_TOP.behavioral.v" \
		$(MGMT_RTL) $(MGMT_CPU) +incdir+integration/tests/frame integration/rtl/FramePllSim.sv integration/rtl/FrameTop.sv \
		integration/tests/frame/FrameIoContentionTb.sv
	@$(CONTENTION_TEST_DIR)/VFrameIoContentionTb

reference-verilate: integrate
	$(MAKE) -C $(REFERENCE_SIM_DIR) verilate TOP=FrameTop RTL_FILELIST=$(REFERENCE_FRAME_FILELIST) TRACE=$(TRACE)
reference-sim: integrate
	$(MAKE) -C $(REFERENCE_SIM_DIR) sim TOP=FrameTop RTL_FILELIST=$(REFERENCE_FRAME_FILELIST) TRACE=$(TRACE) BOOTROM_IMAGE=$(abspath $(REFERENCE_IMAGE)) UART_STOP_TEXT="$(if $(GPIO_EXPECT),$(UART_STOP_TEXT),$(or $(UART_STOP_TEXT),done!))" $(REFERENCE_SIM_ARGS)
reference-test:
	$(PYTHON) $(REGRESSION_TOOL) --root $(FRAME_ROOT) --trace $(TRACE) reference $(if $(REFERENCE_TEST),--test $(REFERENCE_TEST),) $(if $(REFERENCE_TIMEOUT),--timeout $(REFERENCE_TIMEOUT),)

source-tree-check:
	@$(PYTHON) $(FRAME_ROOT)/scripts/check_source_tree.py --root $(FRAME_ROOT)

docs-check:
	@$(PYTHON) $(FRAME_ROOT)/scripts/check_docs.py

clean clean-dry-run:
	$(PYTHON) -B scripts/clean_workspace.py --root "$(FRAME_ROOT)" $(if $(filter clean-dry-run,$@),--dry-run,)

# ECC owns all implementation and analysis stages. Preserve each named run.
ecc-check: ECC_RUN ?= reference-check
ecc-synth: ECC_RUN ?= reference-synth
ecc-floorplan: ECC_RUN ?= reference-floorplan
ecc-preplace: ECC_RUN ?= reference-preplace
ecc-drc: ECC_RUN ?= reference-drc
ECC_RUN ?= reference
ECC_OPT ?= diff_opt
ECC_FLOW = $(PYTHON) integration/scripts/ecc_flow.py $(PLL_OPTION) $(if $(ECC_PLACEMENT_DENSITY),--placement-density "$(ECC_PLACEMENT_DENSITY)") --name "$(ECC_RUN)" --optimization "$(ECC_OPT)" --assembly "$(ASSEMBLY)" --libraries "$(LIBRARIES)"
MUX_LABEL ?= reference

.PHONY: ecc-check ecc-synth ecc-floorplan ecc-preplace ecc-drc ecc-backend ecc-status ecc-resume ecc-signoff mux-ppa
ecc-check ecc-synth ecc-floorplan ecc-preplace ecc-drc ecc-backend: management-rom-check
ecc-check:
	$(ECC_FLOW) --stage check
ecc-synth:
	$(ECC_FLOW) --stage synthesis
ecc-floorplan:
	$(ECC_FLOW) --stage post_floorplan
ecc-preplace:
	$(ECC_FLOW) --stage preplace
ecc-drc:
	$(ECC_FLOW) --stage drc
ecc-backend:
	$(ECC_FLOW) --stage harden
ecc-status ecc-resume ecc-signoff:
	$(ECC_FLOW) --stage $(@:ecc-%=%)
mux-ppa:
	$(PYTHON) integration/scripts/mux_ppa.py --label "$(MUX_LABEL)"

.PHONY: pll-setup pll-verify pll-test user-pll-test
pll-setup:
	$(PYTHON) integration/scripts/pll.py --install
pll-verify:
	$(PYTHON) integration/scripts/pll.py
user-pll-test: pll-verify
	$(PYTHON) integration/scripts/test_user_pll.py --verilator "$(VERILATOR)"
.PHONY: pll-preset-test
pll-preset-test:
	@mkdir -p build/pll
	$(IVERILOG) -g2012 -s FramePllPresetTb -o build/pll/presets.vvp \
		integration/tests/pll/FramePllPresetTb.sv integration/rtl/FramePllPreset.sv integration/rtl/FramePllDecode.sv
	$(VVP) build/pll/presets.vvp

pll-test: pll-verify pll-preset-test management-test user-pll-test
	@mkdir -p build/pll
	$(IVERILOG) -g2012 -s FramePllTb -o build/pll/control.vvp \
		integration/tests/pll/FramePllTb.sv integration/rtl/FramePllControl.sv \
		integration/rtl/FrameClockGate.sv "$(ICS55_PLL_ROOT)/verilog/PLL_TOP.behavioral.v"
	$(VVP) build/pll/control.vvp
	$(PYTHON) integration/scripts/test_pll.py --verilator "$(VERILATOR)"

.PHONY: kit-test reference-kit-test
kit-test reference-kit-test: pll-verify
	$(PYTHON) integration/scripts/test_kit.py $(if $(filter reference-kit-test,$@),--firmware) --repo "$(KIT_REPO)" --commit "$(KIT_COMMIT)" --verilator "$(VERILATOR)"

.PHONY: ecc-audit
ecc-audit:
	$(ECC_FLOW) --stage audit $(if $(ECC_WORKSPACE),--workspace "$(ECC_WORKSPACE)") $(if $(ECC_ARCHIVED_SUMMARY),--archived-summary "$(ECC_ARCHIVED_SUMMARY)")

INTEGRATION_TOOL := $(FRAME_ROOT)/integration/scripts/integrate.py
ASSEMBLY ?= $(FRAME_ROOT)/integration/assembly.json
LIBRARIES ?= $(FRAME_ROOT)/integration/libraries.json
ASSEMBLY_OUTPUT ?= $(FRAME_ROOT)/build/assembly
REFERENCE_ROOT := $(FRAME_ROOT)/integration/reference
REFERENCE_SIM_DIR := $(REFERENCE_ROOT)/dv/verilator
REFERENCE_FRAME_FILELIST := $(REFERENCE_ROOT)/hw/filelist/frame.f
REFERENCE_IMAGE ?= $(REFERENCE_ROOT)/sw/bootrom/hello/retrosoc_fw.bin
REGRESSION_TOOL := $(FRAME_ROOT)/integration/scripts/run_regression.py
CONTROL_TEST_DIR := $(FRAME_ROOT)/build/control-test
CONTENTION_TEST_DIR := $(FRAME_ROOT)/build/contention-test
DOCS_SITE_ROOT := $(FRAME_ROOT)/scripts/docs-site
DOCS_SITE_SOURCE := $(FRAME_ROOT)/build/docs-site
USER_KIT_OUTPUT ?= $(FRAME_ROOT)/dist/user-kit
TAPEOUT_OUTPUT ?= $(FRAME_ROOT)/dist/tapeout
INTEGRATE = $(PYTHON) $(INTEGRATION_TOOL) --root $(FRAME_ROOT) --libraries $(LIBRARIES)

.PHONY: help setup integrate assemble assembly-test macro-test lint manifest-test macro-e2e-test tapeout-export technology-test regression-fast regression control-test io-contention-test reference-verilate reference-sim reference-test source-tree-check docs-check docs-site-install docs-site-prepare docs-site-dev docs-site-build docs-site-preview docs-site-check export-user-kit clean clean-dry-run

help:
	@printf '%s\n' 'Private integration workspace; edit integration/assembly.json.' '  integrate [ASSEMBLY=...] | tapeout-export [TAPEOUT_OUTPUT=...]' 'Debug: assemble | lint | assembly-test | macro-test ARTIFACT=...' 'Maintenance: setup | source-tree-check | regression | technology-test | export-user-kit | docs-site-check' 'Cleanup: clean-dry-run | clean (keeps dist/ and input files)'
setup:
	python3 -m venv .venv
	.venv/bin/python -m pip install -r user-kit/requirements.txt PyYAML
integrate:
	$(INTEGRATE) integrate --assembly $(ASSEMBLY) --output $(ASSEMBLY_OUTPUT) --verilator "$(VERILATOR)"
macro-test:
	@test -n "$(ARTIFACT)" || (echo 'ARTIFACT is required'; exit 2)
	$(INTEGRATE) test "$(ARTIFACT)" --verilator "$(VERILATOR)"
assemble:
	$(INTEGRATE) generate --assembly $(ASSEMBLY) --output $(ASSEMBLY_OUTPUT)
assembly-test:
	$(INTEGRATE) test-assembly --assembly $(ASSEMBLY) --verilator "$(VERILATOR)"
lint: assemble
	$(VERILATOR) --lint-only --timing --timescale 1ns/1ps --Wall -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM -Wno-DECLFILENAME --top-module FrameTop -F $(ASSEMBLY_OUTPUT)/simulation.f
manifest-test:
	$(PYTHON) -m unittest discover -s integration/tests/macros -p 'test_*.py'
macro-e2e-test:
	$(PYTHON) integration/scripts/test_macro_flow.py --verilator "$(VERILATOR)"
tapeout-export:
	$(PYTHON) integration/scripts/export_tapeout.py --root $(FRAME_ROOT) --assembly $(ASSEMBLY) --libraries $(LIBRARIES) --output $(TAPEOUT_OUTPUT)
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

io-contention-test:
	@mkdir -p $(CONTENTION_TEST_DIR)
	@$(VERILATOR) --binary --timing --assert --Wall \
		-Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM -Wno-DECLFILENAME \
		-Wno-BLKSEQ $(VERILATOR_PROCASSINIT_FLAG) \
		--Mdir $(CONTENTION_TEST_DIR) --top-module FrameIoContentionTb \
		integration/rtl/FrameClockGate.sv integration/rtl/FrameDesignControl.sv integration/rtl/DesignIoMux.sv \
		+incdir+integration/tests/frame integration/rtl/FrameTop.sv \
		integration/tests/frame/FrameIoContentionTb.sv
	@$(CONTENTION_TEST_DIR)/VFrameIoContentionTb

reference-verilate: assemble
	$(MAKE) -C $(REFERENCE_SIM_DIR) verilate TOP=FrameTop RTL_FILELIST=$(REFERENCE_FRAME_FILELIST) TRACE=$(TRACE)
reference-sim: assemble
	$(MAKE) -C $(REFERENCE_SIM_DIR) sim TOP=FrameTop RTL_FILELIST=$(REFERENCE_FRAME_FILELIST) TRACE=$(TRACE) BOOTROM_IMAGE=$(REFERENCE_IMAGE) $(REFERENCE_SIM_ARGS)
reference-test:
	$(PYTHON) $(REGRESSION_TOOL) --root $(FRAME_ROOT) --trace $(TRACE) reference $(if $(REFERENCE_TEST),--test $(REFERENCE_TEST),) $(if $(REFERENCE_TIMEOUT),--timeout $(REFERENCE_TIMEOUT),)

source-tree-check:
	@$(PYTHON) $(FRAME_ROOT)/scripts/check_source_tree.py --root $(FRAME_ROOT)

docs-check:
	@$(PYTHON) $(FRAME_ROOT)/scripts/check_docs.py

docs-site-install:
	@npm --prefix $(DOCS_SITE_ROOT) ci

docs-site-prepare:
	@$(PYTHON) $(FRAME_ROOT)/scripts/prepare_docs_site.py \
		--root $(FRAME_ROOT) --output $(DOCS_SITE_SOURCE)

docs-site-dev: docs-site-prepare
	@npm --prefix $(DOCS_SITE_ROOT) run dev

docs-site-build: docs-site-prepare
	@npm --prefix $(DOCS_SITE_ROOT) run build

docs-site-preview:
	@npm --prefix $(DOCS_SITE_ROOT) run preview

docs-site-check: docs-check docs-site-build

export-user-kit:
	@$(PYTHON) $(FRAME_ROOT)/scripts/export_user_kit.py \
		--root $(FRAME_ROOT) --output $(USER_KIT_OUTPUT)

clean clean-dry-run:
	python3 -B scripts/clean_workspace.py --root "$(FRAME_ROOT)" $(if $(filter clean-dry-run,$@),--dry-run,)

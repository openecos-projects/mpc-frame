.DEFAULT_GOAL := help
SHELL := /bin/bash
export PYTHONDONTWRITEBYTECODE := 1
PYTHON ?= $(if $(wildcard .venv/bin/python),$(CURDIR)/.venv/bin/python,python3)
VERILATOR ?= verilator
GTKWAVE ?= gtkwave
TIMEOUT ?= 180
TOOL = $(PYTHON) scripts/macro.py --root "$(CURDIR)" --verilator "$(VERILATOR)" --timeout $(TIMEOUT)
TEST_ARG = $(if $(TEST),--test "$(TEST)",)
.PHONY: help setup init prepare lint check trace netlist-check export wave clean clean-dry-run doctor
help:
	@printf '%s\n' 'Single-macro User Kit' '  setup | init | doctor' '  check | trace | wave | export' '  prepare | lint | netlist-check' '  clean-dry-run | clean (keeps dist/ and macro.json)' 'Optional project description: macro.json describe. Source top: macro.json top (default MacroTop).'
setup:
	python3 -m venv .venv
	.venv/bin/python -m pip install -r requirements.txt
init:
	$(TOOL) init
doctor:
	$(PYTHON) -c 'import sys, pyslang; assert sys.version_info >= (3, 11); print("Python", sys.version.split()[0], "pyslang", pyslang.__version__)'
	$(VERILATOR) --version
	@printf '%s\n' 'CI baseline: Verilator 5.050; C++ compiler and make are required.'
prepare lint:
	$(TOOL) $@
check trace netlist-check:
	$(TOOL) $@ $(TEST_ARG)
export:
	$(TOOL) export
wave:
	$(GTKWAVE) build/waves/rtl-$(if $(TEST),$(TEST),smoke).fst
clean clean-dry-run:
	python3 -B scripts/clean.py --root "$(CURDIR)" $(if $(filter clean-dry-run,$@),--dry-run,)

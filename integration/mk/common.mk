SHELL := /bin/bash
export PYTHONDONTWRITEBYTECODE := 1

FRAME_ROOT := $(CURDIR)
VERILATOR ?= verilator
PYTHON ?= $(if $(wildcard .venv/bin/python),$(CURDIR)/.venv/bin/python,python3)
export PYTHON
TRACE ?= 0

# PROCASSINIT is not available in every otherwise compatible Verilator release.
VERILATOR_PROCASSINIT_FLAG = $(shell \
	tmp=$$(mktemp /tmp/mpc-frame-verilator-probe.XXXXXX.sv); \
	printf 'module m; endmodule\n' > $$tmp; \
	if $(VERILATOR) -Wno-PROCASSINIT --lint-only $$tmp >/dev/null 2>&1; then \
		printf '%s' '-Wno-PROCASSINIT'; \
	fi; \
	rm -f $$tmp)
MACRO_TOOLS ?= git+https://github.com/openecos-projects/mpc-user-kit.git@cf8b00a62c99052a75bff3d84f499cbb23ea34a9

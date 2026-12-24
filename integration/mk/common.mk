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
# A sibling clone can supply the exact release commit before it is on GitHub.
# Use git+file, never the sibling's working tree, unless explicitly requested.
KIT_COMMIT := b65678ab99cd54bbb8c217217a060dad4a2b1470
KIT_CHECKOUT := $(abspath $(FRAME_ROOT)/../mpc-user-kit)
KIT_REPO ?= $(if $(shell git -C "$(KIT_CHECKOUT)" cat-file -e "$(KIT_COMMIT)^{commit}" 2>/dev/null && echo yes),file://$(KIT_CHECKOUT),https://github.com/openecos-projects/mpc-user-kit.git)
MACRO_TOOLS ?= git+$(KIT_REPO)@$(KIT_COMMIT)
ICS55_PLL_ROOT ?= $(FRAME_ROOT)/.local/ics55_ecos_pll
export ICS55_PLL_ROOT
export VERILATOR
REFERENCE_PLL ?= 0
ifneq ($(REFERENCE_PLL),0)
ifneq ($(REFERENCE_PLL),1)
$(error REFERENCE_PLL must be 0 or 1)
endif
PLL_OPTION := --reference-pll
endif
export REFERENCE_PLL
IVERILOG ?= iverilog
VVP ?= vvp

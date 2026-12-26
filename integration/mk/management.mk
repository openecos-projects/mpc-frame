MGMT_COMMON := integration/rtl/FrameUart.sv integration/rtl/FramePllDecode.sv integration/rtl/FramePllPreset.sv integration/rtl/FrameManager.sv integration/rtl/FrameConfigControl.sv
MGMT_CPU := build/management/FrameMgmtCpu.sv
ROM_WORK := build/management/rom
MGMT_RTL := $(ROM_WORK)/FrameRomModel.sv $(MGMT_COMMON)
ROM_CELL := ics55_ecos_rom_256x32_m8_b1
ROM_TEST := integration/tests/management/BootRomTb.sv
ROM_TOOL := integration/scripts/bootrom.py
.PHONY: management-rom-check management-cpu management-rom-setup management-rom-test management-rom-compiler-test
management-rom-setup: management-rom-check
	$(PYTHON) $(ROM_TOOL) --install

.PHONY: management-rom-model
management-rom-model:
	$(PYTHON) $(ROM_TOOL) --render $(ROM_WORK)

management-rom-test: management-rom-model
	cp integration/management/control.romcode $(ROM_WORK)/
	$(IVERILOG) -g2012 -s BootRomTb -o $(ROM_WORK)/portable.vvp $(ROM_WORK)/FrameRomModel.sv $(ROM_TEST)
	cd $(ROM_WORK) && "$(VVP)" portable.vvp

management-rom-compiler-test: management-rom-check management-rom-test management-cpu
	$(PYTHON) $(ROM_TOOL) --stage $(ROM_WORK)/compiler
	cp integration/management/control.romcode $(ROM_WORK)/compiler/
	@set -e; for suffix in _core.v .v; do \
		$(IVERILOG) -g2012 -s BootRomTb -o $(ROM_WORK)/compiler/rom.vvp \
			$(ROM_WORK)/compiler/$(ROM_CELL)$$suffix $(ROM_TEST); \
		(cd $(ROM_WORK)/compiler && "$(VVP)" rom.vvp); \
	done
	$(IVERILOG) -g2012 -s ManagerCoreTb -I integration/tests/management -o $(ROM_WORK)/compiler/core.vvp \
		$(MGMT_CPU) $(MGMT_COMMON) $(ROM_WORK)/compiler/$(ROM_CELL).v integration/tests/management/ManagerCoreTb.sv
	cd $(ROM_WORK)/compiler && "$(VVP)" core.vvp

management-rom-check:
	$(PYTHON) integration/management/build.py

management-cpu: management-rom-model
	$(PYTHON) integration/scripts/management.py --output $(MGMT_CPU)

.PHONY: management-core-test
management-core-test: management-cpu
	$(IVERILOG) -g2012 -s ManagerCoreTb -o build/management/core.vvp \
		-I integration/tests/management $(MGMT_CPU) $(MGMT_RTL) \
		integration/tests/management/ManagerCoreTb.sv
	$(VVP) build/management/core.vvp

MGMT_SOURCES := -I integration/tests/management -I integration/tests/management/fixtures \
	$(MGMT_CPU) $(MGMT_RTL) integration/rtl/FrameClockGate.sv \
	integration/rtl/FrameDesignControl.sv integration/rtl/DesignIoMux.sv \
	integration/rtl/FramePllControl.sv "$(ICS55_PLL_ROOT)/verilog/PLL_TOP.behavioral.v" \
	integration/rtl/FramePllSim.sv integration/rtl/FrameTop.sv

.PHONY: management-test uart-gap-test
uart-gap-test:
	@mkdir -p build/management
	$(IVERILOG) -g2012 -s UartGapTb -I integration/tests/management -o build/management/gap.vvp \
		integration/rtl/FrameUart.sv integration/tests/management/UartGapTb.sv
	$(VVP) build/management/gap.vvp

management-test: pll-verify management-rom-test management-core-test management-host-test uart-gap-test
	$(IVERILOG) -g2012 -s FrameManagerTb -o build/management/manager.vvp $(MGMT_SOURCES) \
		integration/tests/management/FrameManagerTb.sv
	$(VVP) build/management/manager.vvp

.PHONY: management-host-test
management-host-test: pll-verify management-cpu
	$(IVERILOG) -g2012 -s HostTb -o build/management/host.vvp $(MGMT_SOURCES) \
		integration/tests/management/HostTb.sv
	$(PYTHON) integration/tests/management/test_host.py integration/management "$(VVP)" build/management/host.vvp

.PHONY: management-audit mapped-reference-test
management-audit:
	$(PYTHON) integration/scripts/audit_management.py --name "$(ECC_RUN)"
mapped-reference-test:
	$(PYTHON) integration/scripts/test_mapped_reference.py --name "$(ECC_RUN)"

MGMT_RTL := integration/rtl/FrameBootRom.sv integration/rtl/FrameUart.sv integration/rtl/FramePllDecode.sv integration/rtl/FramePllPreset.sv integration/rtl/FrameManager.sv integration/rtl/FrameConfigControl.sv
MGMT_CPU := build/management/FrameMgmtCpu.sv
.PHONY: management-rom-check management-cpu
management-rom-check:
	$(PYTHON) integration/management/build.py

management-cpu:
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

management-test: pll-verify management-core-test management-host-test uart-gap-test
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

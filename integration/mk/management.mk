MGMT_RTL := integration/rtl/FrameBootRom.sv integration/rtl/FrameUart.sv integration/rtl/FramePllDecode.sv integration/rtl/FrameManager.sv integration/rtl/FrameConfigControl.sv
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

# Both simulation modes use a 50 MHz board oscillator.
REFERENCE_PLL ?= 0
ifeq ($(REFERENCE_PLL),1)
SLOT_MHZ := 100
else ifeq ($(REFERENCE_PLL),0)
SLOT_MHZ := 50
else
$(error REFERENCE_PLL must be 0 or 1)
endif
CPU_FREQ_MHZ ?= $(SLOT_MHZ)
TIMER_FREQ_MHZ ?= $(SLOT_MHZ)
ifneq ($(CPU_FREQ_MHZ)/$(TIMER_FREQ_MHZ),$(SLOT_MHZ)/$(SLOT_MHZ))
$(error CPU and timer must use the selected slot clock of $(SLOT_MHZ) MHz)
endif

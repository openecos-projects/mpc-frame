#include "generated/autoconf.h"
#if CONFIG_BOARD_RAM_SIZE_KB > 8192 || CONFIG_BOARD_RAM_SIZE_KB <= 0
#error Board RAM must fit the single 8 MiB PSRAM
#endif
#if CONFIG_BOARD_FLASH_SIZE_KB > 16384 || CONFIG_BOARD_FLASH_SIZE_KB <= 0
#error Board flash must fit the 16 MiB XIP window
#endif
ENTRY(_start)

MEMORY {
  ROM (rx)  : ORIGIN = 0x30000000, LENGTH = CONFIG_BOARD_FLASH_SIZE_KB * 1024
  MEM (rwx) : ORIGIN = 0xc0000000, LENGTH = CONFIG_BOARD_RAM_SIZE_KB * 1024
}

#ifdef CONFIG_LINK_TARGET_XIP
  #define REGION_TEXT ROM
  #define REGION_RODATA ROM
  #define REGION_DATA MEM
  #define REGION_BSS MEM
#else
  #define REGION_TEXT MEM
  #define REGION_RODATA MEM
  #define REGION_DATA MEM
  #define REGION_BSS MEM
#endif

SECTIONS {
  .text : {
    . = ALIGN(4);
    *(entry)
    *(.text .text.*)
  } > REGION_TEXT

  .rodata : {
    . = ALIGN(4);
    *(.rodata .rodata.*)
  } > REGION_RODATA

  .data : {
    . = ALIGN(4);
    _sdata = .;
    *(.data .data.*)
    *(.sdata .sdata.*)
    . = ALIGN(4);
    _edata = .;
  } > REGION_DATA AT > REGION_RODATA

  _sidata = LOADADDR(.data);

  .bss (NOLOAD) : {
    . = ALIGN(4);
    _sbss = .;
    *(.bss .bss.*)
    *(.sbss .sbss.*)
    *(COMMON)
    . = ALIGN(4);
    _ebss = .;
  } > REGION_BSS

  .stack (NOLOAD) : {
    . = ALIGN(16);
    . += 0x1000;
    _stack_pointer = .;
    _stack_top = .;
  } > REGION_BSS

  _heap_start = ALIGN(0x1000);
}

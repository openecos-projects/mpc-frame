#include "main.h"

static void fail(char *message) {
    hal_sys_putstr("gpio fail: ");
    hal_sys_putstr(message);
    hal_sys_putstr("\n\r");
    while (1) {
    }
}

static void delay(volatile unsigned int count) {
    while (count-- != 0u) {
    }
}

static void write_and_check(volatile uint32_t *reg, unsigned int value) {
    *reg = value;
    delay(1000u);
    if (*reg != value) {
        fail("padout readback");
    }
}

void main(void) {
    const unsigned int input_mask = 0xcu;
    const unsigned int expected_input = 0x4u;

    hal_sys_uart_init();
    hal_sys_putstr("gpio soc test start\n\r");

    hal_sys_putstr("gpio step: configure gpio[1:0] as outputs\n\r");
    hal_gpio_set_dir(0x3u);
    // Slot straps now carry GPIO1[28:22]. Drive [28,23,22], sample [27:24].
    const unsigned int extra_outputs = (1u << 28) | (3u << 22);
    REG_GPIO_1_PADDIR = extra_outputs | 0x3u;
    if ((hal_gpio_get_dir() & 0xfu) != 0x3u) {
        fail("gpio0 paddir readback");
    }
    if ((REG_GPIO_1_PADDIR & 0x1fc0000fu) != (extra_outputs | 0x3u)) {
        fail("gpio1 paddir readback");
    }

    hal_sys_putstr("gpio step: drive both output groups\n\r");
    write_and_check(&REG_GPIO_0_PADOUT, 0x0u);
    write_and_check(&REG_GPIO_0_PADOUT, 0x1u);
    write_and_check(&REG_GPIO_0_PADOUT, 0x2u);
    write_and_check(&REG_GPIO_0_PADOUT, 0x3u);
    write_and_check(&REG_GPIO_0_PADOUT, 0x0u);
    write_and_check(&REG_GPIO_1_PADOUT, 0x1u);
    write_and_check(&REG_GPIO_1_PADOUT, 0x2u);
    write_and_check(&REG_GPIO_1_PADOUT, 0x3u);
    write_and_check(&REG_GPIO_1_PADOUT, 0x0u);
    write_and_check(&REG_GPIO_1_PADOUT, 1u << 22);
    write_and_check(&REG_GPIO_1_PADOUT, 1u << 23);
    write_and_check(&REG_GPIO_1_PADOUT, 1u << 28);
    write_and_check(&REG_GPIO_1_PADOUT, 0x0u);

    hal_sys_putstr("gpio step: sample externally driven input bits\n\r");
    delay(1000u);
    if ((hal_gpio_get_input() & input_mask) != expected_input) {
        fail("gpio0 padin external drive");
    }
    if ((REG_GPIO_1_PADIN & input_mask) != expected_input) {
        fail("gpio1 padin external drive");
    }

    if ((REG_GPIO_1_PADIN & 0x0f000000u) != 0x05000000u) {
        fail("slot pads did not return to gpio1");
    }

    hal_sys_putstr("gpio ok\n\r");
    while (1) {
    }
}

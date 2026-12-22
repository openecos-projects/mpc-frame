#include <hal_sys_uart.h>
#include "board.h"

void hal_sys_uart_init(void){
    REG_UART_0_LC = UART_LC_DLAB_MASK | UART_LC_8N1_VALUE;
    REG_UART_0_DLM = (uint8_t)(MPC_SOC_UART_DIVISOR >> 8);
    REG_UART_0_DLL = (uint8_t)MPC_SOC_UART_DIVISOR;
    REG_UART_0_LC = UART_LC_8N1_VALUE;
}

void hal_sys_putchar(char c){
    if (c == '\n') {
        while ((REG_UART_0_LS & 0x20) == 0);
        REG_UART_0_TH = '\r';
    }
    while ((REG_UART_0_LS & 0x20) == 0);
    REG_UART_0_TH = c;

}

void hal_sys_putstr(char *str){
    while (*str != '\0') {
        hal_sys_putchar(*str++);
    }
}

uint8_t hal_sys_getchar(void){
    // Wait until Data Ready (DR) bit (bit 0) of Line Status Register (LSR) is set
    while ((REG_UART_0_LS & 0x01) == 0);
    // Read and return the character from Receiver Buffer Register (RBR)
    return REG_UART_0_RB;
}

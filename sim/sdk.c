#include "uart_safe.h"
#include <stdio.h>

_Static_assert(UART_CFG_APB4 && UART_CFG_DUAL && UART_CFG_APB_WIDTH == 32u, "APB4");
_Static_assert(UART_CFG_DEPTH == UART_DEPTH_RESET + 256u * UART_DEPTH_H_RESET, "capacity");
_Static_assert(UART_CFG_MBIST_COMMANDS == 5120u * UART_CFG_MBIST, "march");
_Static_assert(!UART_CFG_MBIST || UART_CFG_BANKS >= 4u, "memory type");
_Static_assert(UART_CFG_BANKS == UART_CFG_DEPTH / 256u, "banks");
_Static_assert(UART_PCAP_RESET == UART_CFG_RS485 + 2u*UART_CFG_SIR + 4u*UART_CFG_NINE + 8u * !!UART_CFG_TIMEOUT + 16u * UART_CFG_PROTECTION, "policy");
_Static_assert(UART_XCAP_RESET == UART_CFG_RS485 + 2u*UART_CFG_NINE +
               4u*UART_CFG_SIR + 8u*UART_CFG_LIN, "extensions");
static int locked, accesses;
static int try_lock(void *ctx) {
    (void)ctx;
    if (locked) return 1;
    locked = 1;
    return 0;
}
static void unlock(void *ctx) { (void)ctx; locked = 0; }
static int denied(void *ctx, int wr, uint32_t addr, uint8_t *v) {
    (void)ctx; (void)wr; (void)addr;
    ++accesses;
    *v = 0;
    return 1;
}

int main(void) {
    uart_device device = {{NULL, denied}, try_lock, unlock, 0};
    locked = 1;
    if (uart_safe_irq(&device, 1) != UART_BUSY || accesses || !locked) return 2;
    locked = 0;
    if (uart_safe_flow(&device, 0, 0) != UART_ACCESS_ERROR || accesses != 1 || locked) return 3;
    if (uart_safe_normal(&device, 3, UART_CFG_DEPTH) != UART_INVALID || accesses != 1) return 4;
    uart_rate rate;
    if (uart_baud(100000000, 115200, 10000, &rate) != UART_OK || !rate.divisor) return 1;
    printf("DUAL_SDK_PASS depth=%u banks=%u mbist=%u\n",
           UART_CFG_DEPTH, UART_CFG_BANKS, UART_CFG_MBIST);
    return 0;
}

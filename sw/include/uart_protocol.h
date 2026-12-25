#ifndef OPENIP_UART_PROTOCOL_H
#define OPENIP_UART_PROTOCOL_H
#include "uart_config.h"

/* Return zero only on an acknowledged, successful APB transfer. The
 * platform adapter selects the bus privilege and reports terminal errors.
 * Serialize configuration and stop producers before changing line mode. */
typedef int (*uart_transfer_fn)(void *, int, uint32_t, uint8_t *);
typedef struct { void *ctx; uart_transfer_fn access; } uart_bus;
enum { UART_ACCESS_ERROR = -6 };

static inline int uart_bus_byte(uart_bus *b, int write, uint32_t reg, uint8_t *v) {
    if (!b || !b->access || !v || reg > 252 || (reg & 3) || (write != 0 && write != 1))
        return UART_INVALID;
    uint8_t tmp = write ? *v : 0;
    if (b->access(b->ctx, write, reg, &tmp)) return UART_ACCESS_ERROR;
    if (!write) *v = tmp;
    return UART_OK;
}

static inline int uart_program_byte(uart_bus *b, uint32_t reg, uint8_t value) {
    uint8_t actual;
    int rc = uart_bus_byte(b, 1, reg, &value);
    if (!rc) rc = uart_bus_byte(b, 0, reg, &actual);
    return rc ? rc : actual == value ? UART_OK : UART_BUSY;
}

#if UART_CFG_DIRECTION
static inline int uart_auto_duplex(uart_bus *b, unsigned enable) {
    if (enable > 1) return UART_INVALID;
    return uart_program_byte(b, UART_XDIR, enable ? 5 : 0);
}
#endif
#if UART_CFG_SIR
/* Use zero for the normal pulse path or 1..8 for qualified input. */
static inline int uart_optical(uart_bus *b, unsigned loop, unsigned samples) {
    if (loop > 1 || samples > 8 || (loop && samples)) return UART_INVALID;
    return uart_program_byte(b, UART_IRCTRL, (uint8_t)(loop | (samples ? 2 + 4*(samples-1) : 0)));
}
#endif
#if UART_CFG_NINE
/* Configure before selecting filtered 9-bit mode. On error, reinitialize
 * before enabling the receiver because earlier writes can have completed. */
static inline int uart_filter(uart_bus *b, uint8_t addr, uint8_t mask, uint8_t second, unsigned ctl) {
    uint8_t mode;
    if (ctl > 3) return UART_INVALID;
    int rc = uart_bus_byte(b, 0, UART_XMODE, &mode);
    if (!rc && mode) return UART_BUSY;
    if (!rc) rc = uart_program_byte(b, UART_AMASK, mask);
    if (!rc) rc = uart_program_byte(b, UART_XADDR, addr);
    if (!rc) rc = uart_program_byte(b, UART_ADDR2, second);
    if (!rc) rc = uart_program_byte(b, UART_ACTRL, (uint8_t)ctl);
    return rc;
}
#endif
#endif

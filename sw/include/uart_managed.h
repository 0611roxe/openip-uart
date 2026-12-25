#ifndef OPENIP_UART_MANAGED_H
#define OPENIP_UART_MANAGED_H

#include "uart.h"

/* uart_selected with independent direction. The base core reserves this offset. Serialize mode
 * changes and do not post new TX writes while changing the line driver. */

enum uart_direction {
    UART_LISTEN = 0,       /* DE=0, /RE=0 */
    UART_DUPLEX = 1,       /* DE=1, /RE=0 */
    UART_DISCONNECT = 2,   /* DE=0, /RE=1 */
    UART_DRIVE = 3,        /* DE=1, /RE=1 */
    UART_FOLLOW_RTS = 4    /* DE=/RE=!rts_n */
};

static inline int uart_set_direction(uart_port *p, enum uart_direction mode) {
    if (!p || !p->read || !p->write || (unsigned)mode > UART_FOLLOW_RTS)
        return UART_INVALID;
    if (!(p->read(p->ctx, UART_CAP) & UART_CAP_PEEK_MASK)) return UART_UNSUPPORTED;
    if (p->read(p->ctx, UART_FLAGS) & UART_FLAGS_BUSY_MASK) return UART_BUSY;
    if (mode == UART_FOLLOW_RTS &&
        !(p->read(p->ctx, UART_XMODE) & UART_XMODE_RS485_MASK))
        return UART_INVALID;
    p->write(p->ctx, UART_XDIR, (uint8_t)mode);
    return p->read(p->ctx, UART_XDIR) == (uint8_t)mode ? UART_OK : UART_INVALID;
}

#endif

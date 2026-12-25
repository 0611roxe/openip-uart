#include "uart_flow_checked.h"

int uart_flow_checked(uart_port *p, uint8_t flow, uint16_t tx_mark)
{
    if (!p || !p->read || !p->write || flow > 3)
        return UART_INVALID;
    if (p->read(p->ctx, UART_XMODE) || (p->read(p->ctx, UART_FTEST) & 1))
        return UART_BUSY;
    int rc = uart_flow(p, flow, tx_mark);
    if (rc != UART_OK)
        return rc;
    uint8_t actual = p->read(p->ctx, UART_FLOW);
    uint16_t level = p->read(p->ctx, UART_TXMARK);
    level |= (uint16_t)p->read(p->ctx, UART_TXMARK_H) << 8;
    return actual == flow && level == tx_mark ? UART_OK : UART_BUSY;
}

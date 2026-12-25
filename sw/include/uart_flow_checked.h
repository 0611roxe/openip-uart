#ifndef OPENIP_UART_FLOW_CHECKED_H
#define OPENIP_UART_FLOW_CHECKED_H
#include "uart.h"
#ifdef __cplusplus
extern "C" {
#endif

/* Optional companion to uart_flow for the dual-clock kits. The caller owns
 * the configuration port exclusively. An active extension or FIFO test
 * returns UART_BUSY before writes. A readback mismatch also returns UART_BUSY
 * and may leave partial changes. Reinitialize before retrying in that case.
 * uart_port has no transport error channel. */
int uart_flow_checked(uart_port *port, uint8_t flow, uint16_t tx_mark);

#ifdef __cplusplus
}
#endif
#endif

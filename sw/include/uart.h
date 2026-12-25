#ifndef OPENIP_UART_H
#define OPENIP_UART_H
#include <stdint.h>
#include <stddef.h>
#include "uart_regs.h"
#ifdef __cplusplus
extern "C" {
#endif
typedef uint8_t (*uart_read_fn)(void *, uint32_t);
typedef void (*uart_write_fn)(void *, uint32_t, uint8_t);
typedef struct {
    void *ctx;
    uart_read_fn read;
    uart_write_fn write;
} uart_port;
enum { UART_OK=0, UART_AGAIN=-1, UART_INVALID=-2, UART_BUSY=-3, UART_LINE=-4, UART_RATE=-5, UART_UNSUPPORTED=-9 };
typedef struct {
    uint16_t divisor;
    uint8_t fraction;
    uint32_t actual_baud, error_ppm; /* absolute error rounded up */
} uart_rate;
typedef struct { uint8_t data, status; } uart_sample;
typedef struct {
    const uint8_t *tx;
    size_t tx_left;
    uart_sample *rx;
    size_t rx_free;
    uint8_t modem, busy, cause;
} uart_transfer;

int uart_baud(uint32_t clock_hz, uint32_t baud, uint32_t limit_ppm, uart_rate *rate);
int uart_init_checked(uart_port *p, uint32_t clock_hz, uint32_t baud, uint8_t format,
                      uint8_t fifo, uint32_t limit_ppm, uart_rate *rate);
int uart_send(uart_port *p, const uint8_t *data, size_t length, size_t *sent);
int uart_receive(uart_port *p, uart_sample *data, size_t length, size_t *received);
int uart_service(uart_port *p, uart_transfer *transfer);
uint16_t uart_depth(uart_port *p);
uint16_t uart_tx_count(uart_port *p);
uint16_t uart_rx_count(uart_port *p);
int uart_flow(uart_port *p, uint8_t flow, uint16_t tx_mark);
int uart_mode(uart_port *p, uint8_t mode, uint8_t address);
int uart_put9(uart_port *p, uint16_t word);
int uart_get9(uart_port *p, uint16_t *word, uint8_t *status);
int uart_lin_rate(uart_port *p, uint32_t *q8);
int uart_rs485_guards(uart_port *p, uint8_t lead, uint8_t tail);
int uart_lin_configure(uart_port *p, uint8_t length, uint8_t classic);
int uart_lin_fields(uint8_t id, const uint8_t *data, size_t length,
                    uint8_t classic, uint8_t *pid, uint8_t *checksum);
void uart_reset(uart_port *p);
uart_port uart_mmio(uintptr_t base);
uart_port uart_mmio8(uintptr_t base);
uart_port uart_mmio16(uintptr_t base);
int uart_init(uart_port *p, uint32_t clock_hz, uint32_t baud, uint8_t format, uint8_t fifo);
int uart_try_put(uart_port *p, uint8_t value);
int uart_try_get(uart_port *p, uint8_t *value, uint8_t *status);
int uart_write_byte(uart_port *p, uint8_t value, uint32_t polls);
void uart_irq_mask(uart_port *p, uint8_t mask);
uint8_t uart_irq_cause(uart_port *p);
void uart_dma_ack(uart_port *p);
#ifdef __cplusplus
}
#endif
#endif

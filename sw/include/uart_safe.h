#ifndef OPENIP_UART_SAFE_H
#define OPENIP_UART_SAFE_H
#include "uart_config.h"

#ifdef __cplusplus
extern "C" {
#endif

/* One shared, zero-initialized device per instance. All callbacks receive
 * bus.ctx. A nonzero try_lock return means contention, including ISR reentry.
 * No operation spins. Stop external producers before changing configuration. */
typedef struct {
    uart_bus bus;
    int (*try_lock)(void *);
    void (*unlock)(void *);
    unsigned recovery;
} uart_device;

enum { UART_VERIFY_ERROR = -7, UART_NEEDS_RESET = -8 };

/* A failed write or subsequent error requires explicit destructive recovery.
 * A successful reset clears recovery. Reinitialize before enabling traffic. */
int uart_safe_reset(uart_device *d);
int uart_safe_init(uart_device *d, uint32_t clock_hz, uint32_t baud, uint8_t format,
                   uint8_t fifo, uint32_t limit_ppm, uart_rate *rate);
int uart_safe_irq(uart_device *d, uint8_t mask);
int uart_safe_flow(uart_device *d, uint8_t flow, uint16_t tx_mark);
/* Enter from ordinary 8N1 with flow off. Direction 4 follows RTS, 5 is
 * automatic duplex, 0 leaves the external transceiver in listen mode. */
int uart_safe_mode(uart_device *d, uint8_t mode, uint8_t address, uint8_t direction);
/* Explicitly release the external driver before changing RTS ownership. */
int uart_safe_normal(uart_device *d, uint8_t flow, uint16_t tx_mark);
/* Nonblocking ordinary UART. An accepted RX character returns UART_OK even
 * with a line error. Check sample.status for PE, FE, BI and OE before use.
 * On failure the output is unchanged. A read after RXTAKE can fail after
 * consumption. Quiesce the link and recover before trying again. */
int uart_safe_put(uart_device *d, uint8_t data);
int uart_safe_get(uart_device *d, uart_sample *sample);

#if UART_CFG_INDEPENDENT_RTS
/* Zero selects the normal FCR receive threshold. */
int uart_safe_rts_mark(uart_device *d, uint16_t mark);
#endif
#if UART_CFG_DMA_MODES
enum { UART_DMA_ACK = 0, UART_DMA_LEVEL = 1 };
int uart_safe_dma_mode(uart_device *d, uint8_t mode);
#endif
#if UART_CFG_AUTO_ADDRESS
/* Hold off other producers until the last data byte has been enqueued. */
int uart_safe_start9(uart_device *d, uint8_t address, uint8_t first);
int uart_safe_data9(uart_device *d, uint8_t data);
#endif

#ifdef __cplusplus
}
#endif
#endif

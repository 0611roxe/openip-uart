/* The caller supplies an exclusive, reset device with APB and lock callbacks.
 * sclk_hz is the serial reference clock frequency, in Hz. */
#include "uart_safe.h"

int send_character(uart_device *device, uint32_t sclk_hz, uint8_t byte)
{
    uart_rate rate;
    int rc = uart_safe_init(device, sclk_hz, 115200, 0x03, 0x01, 10000, &rate);
    if (rc != UART_OK)
        return rc;
    /* Success means queued. Wait for FLAGS.IDLE before stopping the clock. */
    return uart_safe_put(device, byte);
}

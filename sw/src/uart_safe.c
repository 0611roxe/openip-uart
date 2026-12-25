#include "uart_safe.h"

/* rc is sticky. No additional bus transfer is issued after the first failure,
 * including readback failures. Never blindly retry a side-effecting access. */
typedef struct {
    uart_device *device;
    int rc;
    unsigned dirty;
} transaction;

static int begin(transaction *t, uart_device *d, int reset)
{
    if (!d || !d->bus.access || !d->try_lock || !d->unlock)
        return UART_INVALID;
    if (d->try_lock(d->bus.ctx))
        return UART_BUSY;
    if (d->recovery && !reset) {
        d->unlock(d->bus.ctx);
        return UART_NEEDS_RESET;
    }
    *t = (transaction){d, UART_OK, 0};
    return UART_OK;
}

static int finish(transaction *t)
{
    uart_device *d = t->device;
    if (t->rc && t->dirty)
        d->recovery = 1;
    d->unlock(d->bus.ctx);
    return t->rc;
}

static uint8_t read_reg(transaction *t, uint32_t reg)
{
    uint8_t value = 0;
    if (!t->rc)
        t->rc = uart_bus_byte(&t->device->bus, 0, reg, &value);
    return value;
}

static void write_reg(transaction *t, uint32_t reg, uint8_t value)
{
    if (!t->rc) {
        t->dirty = 1;
        t->rc = uart_bus_byte(&t->device->bus, 1, reg, &value);
    }
}

static void expect(transaction *t, uint32_t reg, uint8_t value)
{
    uint8_t observed = read_reg(t, reg);
    if (!t->rc && observed != value)
        t->rc = UART_VERIFY_ERROR;
}

static void program(transaction *t, uint32_t reg, uint8_t value)
{
    write_reg(t, reg, value);
    expect(t, reg, value);
}

static void reject_if(transaction *t, uint32_t reg, uint8_t mask)
{
    uint8_t value = read_reg(t, reg);
    if (!t->rc && (value & mask))
        t->rc = UART_BUSY;
}

static void window(transaction *t)
{
    reject_if(t, UART_LCR, UART_LCR_DLAB_MASK);
    reject_if(t, UART_FTEST, 1);
}

static void check_options(transaction *t)
{
    uint8_t status = read_reg(t, 0xfcu);
    if (!t->rc && (status & 15u) != UART_CFG_OPTIONS)
        t->rc = UART_UNSUPPORTED;
}

static void idle(transaction *t)
{
    window(t);
    reject_if(t, UART_LCR, UART_LCR_BC_MASK);
    uint8_t cap = read_reg(t, UART_CAP);
    if (!t->rc && !(cap & UART_CAP_PEEK_MASK)) t->rc = UART_UNSUPPORTED;
    uint8_t flags = read_reg(t, UART_FLAGS);
    if (!t->rc && (flags & (UART_FLAGS_BUSY_MASK | UART_FLAGS_EMPTY_MASK)) != UART_FLAGS_EMPTY_MASK)
        t->rc = UART_BUSY;
}

static void listen(transaction *t)
{
#if UART_CFG_DIRECTION
    program(t, UART_XDIR, 0);
#else
    (void)t;
#endif
}

static void set_flow(transaction *t, uint8_t flow, uint16_t mark)
{
    /* The high write stages a value. The low write commits both bytes. */
    write_reg(t, UART_TXMARK_H, mark >> 8);
    program(t, UART_TXMARK, (uint8_t)mark);
    expect(t, UART_TXMARK_H, mark >> 8);
    program(t, UART_FLOW, flow);
}

int uart_safe_reset(uart_device *d)
{
    transaction t;
    int rc = begin(&t, d, 1);
    if (rc) return rc;
    /* A nonzero scratch sentinel detects a lost reset even from idle. */
    program(&t, UART_SCR, 0x5a);
    write_reg(&t, UART_RESET, 0xa5);
    expect(&t, UART_SCR, 0);
    expect(&t, UART_LCR, 0);
    expect(&t, UART_IER, 0);
    expect(&t, UART_XMODE, 0);
    expect(&t, UART_FLOW, 0);
#if UART_CFG_DIRECTION
    expect(&t, UART_XDIR, 0);
#endif
    if (!t.rc) d->recovery = 0;
    return finish(&t);
}

int uart_safe_init(uart_device *d, uint32_t clock_hz, uint32_t baud, uint8_t format,
                   uint8_t fifo, uint32_t limit_ppm, uart_rate *rate)
{
    if (!rate || (format & 0xc0) || (fifo & 0x38)) return UART_INVALID;
    uart_rate selected;
    int rc = uart_baud(clock_hz, baud, limit_ppm, &selected);
    if (rc) return rc;
    transaction t;
    rc = begin(&t, d, 0);
    if (rc) return rc;
    idle(&t);
    reject_if(&t, UART_XMODE, 0xff);
    check_options(&t);
    expect(&t, UART_XCAP, UART_XCAP_RESET);
    expect(&t, UART_PCAP, UART_PCAP_RESET);
    expect(&t, UART_DEPTH, UART_DEPTH_RESET);
    expect(&t, UART_DEPTH_H, UART_DEPTH_H_RESET);
    listen(&t);
    program(&t, UART_IER, 0);
    program(&t, UART_LCR, format | UART_LCR_DLAB_MASK);
    write_reg(&t, UART_DLM, selected.divisor >> 8);
    write_reg(&t, UART_DLL, (uint8_t)selected.divisor);
    write_reg(&t, UART_FRAC, selected.fraction);
    expect(&t, UART_DLM, selected.divisor >> 8);
    expect(&t, UART_DLL, (uint8_t)selected.divisor);
    expect(&t, UART_FRAC, selected.fraction);
    write_reg(&t, UART_FCR, fifo | UART_FCR_TXRST_MASK | UART_FCR_RXRST_MASK);
    expect(&t, UART_SFCR, fifo & 0xc1);
    program(&t, UART_LCR, format);
    program(&t, UART_HTX, 0);
    set_flow(&t, 0, 0);
    write_reg(&t, UART_DMASA, UART_DMASA_ACK_MASK);
    if (!t.rc) *rate = selected;
    return finish(&t);
}

int uart_safe_irq(uart_device *d, uint8_t mask)
{
    if (mask > 15) return UART_INVALID;
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    window(&t);
    program(&t, UART_IER, mask);
    return finish(&t);
}

int uart_safe_flow(uart_device *d, uint8_t flow, uint16_t tx_mark)
{
    if (flow > 3 || tx_mark >= UART_CFG_DEPTH) return UART_INVALID;
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    window(&t);
    reject_if(&t, UART_XMODE, 0xff);
#if UART_CFG_DIRECTION
    reject_if(&t, UART_XDIR, 0xff);
#endif
    set_flow(&t, flow, tx_mark);
    return finish(&t);
}

int uart_safe_normal(uart_device *d, uint8_t flow, uint16_t tx_mark)
{
    if (flow > 3 || tx_mark >= UART_CFG_DEPTH) return UART_INVALID;
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    idle(&t);
    listen(&t);
#if UART_XCAP_RESET
    program(&t, UART_XMODE, 0);
#endif
    set_flow(&t, flow, tx_mark);
    return finish(&t);
}

int uart_safe_mode(uart_device *d, uint8_t mode, uint8_t address, uint8_t direction)
{
    if (!(mode & 15) || (mode & 0xc0) || (mode & 15 & ~UART_XCAP_RESET) ||
        ((mode & 16) && !(mode & 2)) || ((mode & 32) && !(mode & 16)) ||
        ((mode & 8) && (mode & 7)) || ((mode & 4) && (mode & 3)) ||
        (direction && (!(mode & 1) || (direction != 4 && direction != 5))))
        return UART_INVALID;
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    idle(&t);
    reject_if(&t, UART_XMODE, 0xff);
    reject_if(&t, UART_FLOW, 3);
    reject_if(&t, UART_MCR, UART_MCR_LOOP_MASK);
    expect(&t, UART_LCR, 3);
    listen(&t);
    if (mode & UART_XMODE_FILTER_MASK)
        program(&t, UART_XADDR, address);
    program(&t, UART_XMODE, mode);
#if UART_CFG_DIRECTION
    if (direction) program(&t, UART_XDIR, direction);
#endif
    return finish(&t);
}

int uart_safe_put(uart_device *d, uint8_t data)
{
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    window(&t);
    reject_if(&t, UART_XMODE, 0xff);
    uint8_t flags = read_reg(&t, UART_FLAGS);
    if (!t.rc && !(flags & UART_FLAGS_ROOM_MASK)) t.rc = UART_AGAIN;
    write_reg(&t, UART_THR, data);
    return finish(&t);
}

int uart_safe_get(uart_device *d, uart_sample *sample)
{
    if (!sample) return UART_INVALID;
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    window(&t);
    reject_if(&t, UART_XMODE, 0xff);
    if (!t.rc) t.dirty = 1; /* RXTAKE can consume a character. */
    uint8_t status = read_reg(&t, UART_RXTAKE);
    if (!t.rc && !(status & UART_RXTAKE_DR_MASK)) {
        t.dirty = 0;
        t.rc = UART_AGAIN;
    }
    uint8_t data = read_reg(&t, UART_RXDATA);
    if (!t.rc) *sample = (uart_sample){data, status};
    return finish(&t);
}

#if UART_CFG_INDEPENDENT_RTS
int uart_safe_rts_mark(uart_device *d, uint16_t mark)
{
    if (mark >= UART_CFG_DEPTH) return UART_INVALID;
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    window(&t);
    check_options(&t);
    write_reg(&t, UART_RTSMARK_H, mark >> 8);
    program(&t, UART_RTSMARK, (uint8_t)mark);
    expect(&t, UART_RTSMARK_H, mark >> 8);
    return finish(&t);
}
#endif

#if UART_CFG_DMA_MODES
int uart_safe_dma_mode(uart_device *d, uint8_t mode)
{
    if (mode > UART_DMA_LEVEL) return UART_INVALID;
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    idle(&t);
    check_options(&t);
    program(&t, UART_DMASEL, mode);
    return finish(&t);
}
#endif

#if UART_CFG_AUTO_ADDRESS
static void ready9(transaction *t)
{
    uint8_t mode = read_reg(t, UART_XMODE);
    if (!t->rc && !(mode & UART_XMODE_NINE_MASK)) t->rc = UART_BUSY;
    check_options(t);
    reject_if(t, UART_OPTSTAT, UART_OPTSTAT_ARMED_MASK);
}

int uart_safe_start9(uart_device *d, uint8_t address, uint8_t first)
{
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    idle(&t);
    ready9(&t);
    uint8_t flags = read_reg(&t, UART_FLAGS);
    if (!t.rc && !(flags & UART_FLAGS_FIFO_MASK)) t.rc = UART_BUSY;
    program(&t, UART_TXADDR, address);
    expect(&t, UART_OPTSTAT, UART_OPTSTAT_RESET | UART_OPTSTAT_ARMED_MASK);
    write_reg(&t, UART_THR, first);
    expect(&t, UART_OPTSTAT, UART_OPTSTAT_RESET);
    return finish(&t);
}

int uart_safe_data9(uart_device *d, uint8_t data)
{
    transaction t;
    int rc = begin(&t, d, 0);
    if (rc) return rc;
    window(&t);
    ready9(&t);
    uint8_t flags = read_reg(&t, UART_FLAGS);
    if (!t.rc && !(flags & UART_FLAGS_ROOM_MASK)) t.rc = UART_AGAIN;
    write_reg(&t, UART_THR, data);
    return finish(&t);
}
#endif

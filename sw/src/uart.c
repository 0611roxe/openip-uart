#include "uart.h"

static uint8_t read_word(void *ctx, uint32_t offset) {
    return (uint8_t)*(volatile uint32_t *)((uintptr_t)ctx + offset);
}
static void write_word(void *ctx, uint32_t offset, uint8_t byte) {
    *(volatile uint32_t *)((uintptr_t)ctx + offset) = byte;
}
uart_port uart_mmio(uintptr_t base) {
    uart_port port = {(void *)base, read_word, write_word};
    return port;
}
static uint8_t read8(void *ctx, uint32_t off) {
    return *(volatile uint8_t *)((uintptr_t)ctx + off);
}
static void write8(void *ctx, uint32_t off, uint8_t v) {
    *(volatile uint8_t *)((uintptr_t)ctx + off) = v;
}
static uint8_t read16(void *ctx, uint32_t off) {
    return (uint8_t)*(volatile uint16_t *)((uintptr_t)ctx + off);
}
static void write16(void *ctx, uint32_t off, uint8_t v) {
    *(volatile uint16_t *)((uintptr_t)ctx + off) = v;
}
uart_port uart_mmio8(uintptr_t base) {
    return (uart_port){(void *)base,read8,write8};
}
uart_port uart_mmio16(uintptr_t base) {
    return (uart_port){(void *)base,read16,write16};
}
static int choose_rate(uint32_t clock_hz, uint32_t baud, uint32_t limit_ppm,
                       uart_rate *rate, int fractional) {
    if (!rate || !baud || baud > clock_hz/16) return UART_INVALID;
    uint64_t scale = 16ull * clock_hz;
    uint32_t step = fractional ? 1 : 256;
    uint64_t base = (uint64_t)baud * step;
    uint64_t maximum = fractional ? 0xffffffu : 0xffffu;
    uint64_t q = scale / base;
    uint64_t rem = scale % base;
    if (q > maximum || (q == maximum && rem)) return UART_INVALID;
    /* Compare errors in baud, not in divisor units. All products fit uint64_t. */
    if (rem*(q+1) > (base-rem)*q) ++q;
    q *= step;
    uint64_t target = q * baud;
    uint64_t delta = scale > target ? scale-target : target-scale;
    rate->divisor = (uint16_t)(q>>8);
    rate->fraction = (uint8_t)q;
    rate->actual_baud = (uint32_t)((scale+q/2)/q);
    rate->error_ppm = (uint32_t)((delta*1000000 + target-1)/target);
    return rate->error_ppm > limit_ppm ? UART_RATE : UART_OK;
}
int uart_baud(uint32_t clock_hz, uint32_t baud, uint32_t limit_ppm, uart_rate *rate) {
    return choose_rate(clock_hz,baud,limit_ppm,rate,1);
}
int uart_init(uart_port *p, uint32_t clock_hz, uint32_t baud, uint8_t format, uint8_t fifo) {
    uart_rate rate;
    return uart_init_checked(p,clock_hz,baud,format,fifo,10000,&rate);
}
int uart_init_checked(uart_port *p, uint32_t clock_hz, uint32_t baud, uint8_t format,
                      uint8_t fifo, uint32_t limit_ppm, uart_rate *rate) {
    if (!p || !p->read || !p->write || !baud || baud > clock_hz/16 ||
        (format & 0xc0) || (fifo & 0x38)) return UART_INVALID;
    uint8_t cap=p->read(p->ctx,UART_CAP);
    int rc = choose_rate(clock_hz,baud,limit_ppm,rate,cap & UART_CAP_FRAC_MASK);
    if (rc) return rc;
    if ((fifo & UART_FCR_EN_MASK) && !uart_depth(p)) return UART_INVALID;
    uint16_t div = rate->divisor;
    if (!(cap & UART_CAP_PEEK_MASK)) return UART_UNSUPPORTED;
    if (p->read(p->ctx, UART_FLAGS) & UART_FLAGS_BUSY_MASK) return UART_BUSY;
    p->write(p->ctx, UART_LCR, format | UART_LCR_DLAB_MASK);
    if (p->read(p->ctx, UART_LCR) != (format | UART_LCR_DLAB_MASK)) return UART_BUSY;
    p->write(p->ctx, UART_DLM, div >> 8);
    p->write(p->ctx, UART_DLL, (uint8_t)div);
    if (cap & UART_CAP_FRAC_MASK) p->write(p->ctx, UART_FRAC, rate->fraction);
    /* Both engines are still inhibited by DLAB. Discard bytes staged
       while the old divisor was zero before enabling the new line rate. */
    p->write(p->ctx, UART_FCR, fifo | UART_FCR_TXRST_MASK | UART_FCR_RXRST_MASK);
    p->write(p->ctx, UART_LCR, format);
    if (p->read(p->ctx, UART_LCR) != format) return UART_BUSY;
    uart_irq_mask(p, 0);
    p->write(p->ctx, UART_HTX, 0);
    p->write(p->ctx, UART_FLOW, 0);
    p->write(p->ctx, UART_TXMARK_H, 0);
    p->write(p->ctx, UART_TXMARK, 0);
    uart_dma_ack(p);
    return UART_OK;
}
static int prefix_pending(uart_port *p) {
    return (p->read(p->ctx, 0xfcu) & 0x80u) != 0;
}
int uart_try_put(uart_port *p, uint8_t value) {
    if (p->read(p->ctx, UART_LCR) & UART_LCR_DLAB_MASK) return UART_BUSY;
    if (prefix_pending(p)) return UART_BUSY;
    if (!(p->read(p->ctx, UART_FLAGS) & UART_FLAGS_ROOM_MASK)) return UART_AGAIN;
    p->write(p->ctx, UART_THR, value);
    return UART_OK;
}
int uart_try_get(uart_port *p, uint8_t *value, uint8_t *status) {
    if (!value || !status) return UART_INVALID;
    if (p->read(p->ctx, UART_LCR) & UART_LCR_DLAB_MASK) return UART_BUSY;
    *status = p->read(p->ctx, UART_RXTAKE);
    if (*status & UART_LSR_DR_MASK) *value = p->read(p->ctx, UART_RXDATA);
    if (*status & 0x1e) return UART_LINE;
    return (*status & UART_LSR_DR_MASK) ? UART_OK : UART_AGAIN;
}
int uart_write_byte(uart_port *p, uint8_t value, uint32_t polls) {
    while (polls--) {
        int rc = uart_try_put(p, value);
        if (rc != UART_AGAIN) return rc;
    }
    return UART_AGAIN;
}
void uart_irq_mask(uart_port *p, uint8_t mask) { p->write(p->ctx, UART_IER, mask & 15); }
uint8_t uart_irq_cause(uart_port *p) { return p->read(p->ctx, UART_IIR) & UART_IIR_ID_MASK; }
void uart_dma_ack(uart_port *p) { p->write(p->ctx, UART_DMASA, UART_DMASA_ACK_MASK); }

void uart_reset(uart_port *p) { p->write(p->ctx, UART_RESET, 0xa5); }
/* The low byte must be read first, with exclusive access to this pair. */
static uint16_t read_pair(uart_port *p, uint32_t low, uint32_t high) {
    uint16_t value=p->read(p->ctx,low);
    return value | ((uint16_t)p->read(p->ctx,high)<<8);
}
uint16_t uart_depth(uart_port *p) { return read_pair(p,UART_DEPTH,UART_DEPTH_H); }
uint16_t uart_tx_count(uart_port *p) { return read_pair(p,UART_TXCOUNT,UART_TXCOUNT_H); }
uint16_t uart_rx_count(uart_port *p) { return read_pair(p,UART_RXCOUNT,UART_RXCOUNT_H); }

int uart_flow(uart_port *p, uint8_t flow, uint16_t tx_mark) {
    if (!p || !p->write || !p->read || flow>3 ||
        (tx_mark && tx_mark>=uart_depth(p))) return UART_INVALID;
    if (flow && !(p->read(p->ctx, UART_CAP)&UART_CAP_AUTO_MASK)) return UART_INVALID;
    p->write(p->ctx, UART_FLOW, flow);
    p->write(p->ctx, UART_TXMARK_H, (uint8_t)(tx_mark>>8));
    p->write(p->ctx, UART_TXMARK, (uint8_t)tx_mark);
    return UART_OK;
}
/* One exclusive producer. While filling, hardware can only free more room. */
int uart_send(uart_port *p, const uint8_t *data, size_t length, size_t *sent) {
    if (!p || !p->read || !p->write || !sent || (length && !data)) return UART_INVALID;
    *sent=0;
    if (!length) return UART_OK;
    if (p->read(p->ctx,UART_LCR)&UART_LCR_DLAB_MASK) return UART_BUSY;
    if (prefix_pending(p)) return UART_BUSY;
    uint8_t flags=p->read(p->ctx,UART_FLAGS);
    if (!(flags&UART_FLAGS_ROOM_MASK)) return UART_AGAIN;
    size_t room=1;
    if (flags&UART_FLAGS_FIFO_MASK) {
        uint16_t depth=uart_depth(p);
        uint16_t used=uart_tx_count(p);
        if (used>=depth) return UART_AGAIN;
        room=depth-used;
    }
    if (length>room) length=room;
    for (;*sent<length;++*sent) p->write(p->ctx,UART_THR,data[*sent]);
    return UART_OK;
}
int uart_receive(uart_port *p, uart_sample *data, size_t length, size_t *received) {
    if (!p || !p->read || !received || (length && !data)) return UART_INVALID;
    *received=0;
    if (!length) return UART_OK;
    if (p->read(p->ctx,UART_LCR)&UART_LCR_DLAB_MASK) return UART_BUSY;
    int rc=UART_AGAIN;
    while (*received<length) {
        uint8_t status=p->read(p->ctx,UART_RXTAKE);
        if (status&0x1e) rc=UART_LINE;
        if (!(status&UART_LSR_DR_MASK)) break;
        data[*received].status=status;
        data[*received].data=p->read(p->ctx,UART_RXDATA);
        ++*received;
        if (rc==UART_AGAIN) rc=UART_OK;
    }
    return rc;
}
/* One cause per call. Re-enter while IRQ remains asserted, with a bounded budget. */
int uart_service(uart_port *p, uart_transfer *t) {
    if (!p || !p->read || !p->write || !t || (t->tx_left && !t->tx) ||
        (t->rx_free && !t->rx)) return UART_INVALID;
    if (p->read(p->ctx,UART_LCR)&UART_LCR_DLAB_MASK) return UART_BUSY;
    size_t n=0;
    int rc;
    if (t->tx_left && prefix_pending(p)) return UART_BUSY;
    t->cause=uart_irq_cause(p);
    switch (t->cause) {
    case 0:
        t->modem=p->read(p->ctx,UART_MSR);
        return UART_OK;
    case 2:
        rc=uart_send(p,t->tx,t->tx_left,&n);
        if (n) { t->tx+=n; t->tx_left-=n; }
        if (!t->tx_left) uart_irq_mask(p,p->read(p->ctx,UART_IER)&~UART_IER_TX_MASK);
        return rc;
    case 4: case 6: case 12:
        if (!t->rx_free) return UART_AGAIN;
        rc=uart_receive(p,t->rx,t->rx_free,&n);
        if (n) { t->rx+=n; t->rx_free-=n; }
        return rc;
    case 7:
        t->busy=p->read(p->ctx,UART_USR);
        return UART_OK;
    default:
        return UART_AGAIN;
    }
}

/* Serialize mode changes with all other bus users. A live mode must be
 * disabled before changing the local address or the underlying divisor. */
int uart_mode(uart_port *p, uint8_t mode, uint8_t address) {
    if (!p || !p->read || !p->write || (mode & 0xc0)) return UART_INVALID;
    uint8_t caps=p->read(p->ctx,UART_XCAP);
    if ((mode & 15 & ~caps) ||
        ((mode & UART_XMODE_FILTER_MASK) && !(mode & UART_XMODE_NINE_MASK)) ||
        ((mode & UART_XMODE_BCAST_MASK) && !(mode & UART_XMODE_FILTER_MASK)) ||
        ((mode & UART_XMODE_LIN_MASK) && (mode & 7)) ||
        ((mode & UART_XMODE_SIR_MASK) && (mode & 3))) return UART_INVALID;
    if (!caps) return UART_OK;
    if (!(p->read(p->ctx, UART_CAP) & UART_CAP_PEEK_MASK)) return UART_UNSUPPORTED;
    if (p->read(p->ctx, UART_FLAGS) & UART_FLAGS_BUSY_MASK) return UART_BUSY;
    if (mode && (p->read(p->ctx,UART_LCR)!=3 ||
                 (p->read(p->ctx,UART_MCR) & UART_MCR_LOOP_MASK) ||
                  p->read(p->ctx,UART_FLOW))) return UART_INVALID;
    if ((mode & UART_XMODE_FILTER_MASK) && p->read(p->ctx,UART_XADDR)!=address) {
        if (p->read(p->ctx,UART_XMODE)) return UART_BUSY;
        p->write(p->ctx,UART_XADDR,address);
        if (p->read(p->ctx,UART_XADDR)!=address) return UART_BUSY;
    }
    p->write(p->ctx,UART_XSTAT,UART_XSTAT_REJECT_MASK);
    p->write(p->ctx,UART_XMODE,mode);
    if (p->read(p->ctx,UART_XSTAT) & UART_XSTAT_REJECT_MASK) return UART_BUSY;
    return p->read(p->ctx,UART_XMODE)==mode ? UART_OK : UART_BUSY;
}

int uart_put9(uart_port *p, uint16_t word) {
    if (!p || !p->read || !p->write || word>511 ||
        !(p->read(p->ctx,UART_XMODE) & UART_XMODE_NINE_MASK)) return UART_INVALID;
    if (prefix_pending(p)) return UART_BUSY;
    if (!(p->read(p->ctx,UART_FLAGS) & UART_FLAGS_ROOM_MASK)) return UART_AGAIN;
    p->write(p->ctx,word & 256 ? UART_TX9 : UART_THR,(uint8_t)word);
    return UART_OK;
}

int uart_get9(uart_port *p, uint16_t *word, uint8_t *status) {
    if (!p || !p->read || !word || !status ||
        !(p->read(p->ctx,UART_XMODE) & UART_XMODE_NINE_MASK)) return UART_INVALID;
    uint8_t value=0;
    int rc=uart_try_get(p,&value,status);
    if (*status & UART_LSR_DR_MASK)
        *word=value | ((uint16_t)(p->read(p->ctx,UART_RX9) & UART_RX9_TAKEN_MASK)<<8);
    return rc;
}

/* A header can arrive between reads. Discard snapshots spanning a lock loss.
 * The caller must read within one frame, before the next break. */
int uart_lin_rate(uart_port *p, uint32_t *q8) {
    if (!p || !p->read || !q8 || !(p->read(p->ctx,UART_XMODE) & UART_XMODE_LIN_MASK))
        return UART_INVALID;
    if (!(p->read(p->ctx,UART_XSTAT) & UART_XSTAT_LOCK_MASK)) return UART_AGAIN;
    uint32_t rate=(uint32_t)p->read(p->ctx,UART_LINDH)<<16;
    rate|=(uint32_t)p->read(p->ctx,UART_LINDL)<<8;
    rate|=p->read(p->ctx,UART_LINFR);
    if (!(p->read(p->ctx,UART_XSTAT) & UART_XSTAT_LOCK_MASK)) return UART_AGAIN;
    *q8=rate;
    return UART_OK;
}

/* Configure before entering an extended mode. The caller has exclusive APB
 * ownership and must keep the port out of reset until readback completes. */
static int config_access(uart_port *p, uint8_t cap) {
    if (!p || !p->read || !p->write || !(p->read(p->ctx,UART_XCAP)&cap))
        return UART_INVALID;
    if (p->read(p->ctx,UART_XMODE) || p->read(p->ctx,UART_FTEST)) return UART_BUSY;
    return UART_OK;
}

int uart_rs485_guards(uart_port *p, uint8_t lead, uint8_t tail) {
    if (!lead || !tail) return UART_INVALID;
    int rc=config_access(p,UART_XCAP_RS485_MASK);
    if (rc!=UART_OK) return rc;
    p->write(p->ctx,UART_RSLEAD,lead);
    p->write(p->ctx,UART_RSTAIL,tail);
    return p->read(p->ctx,UART_RSLEAD)==lead && p->read(p->ctx,UART_RSTAIL)==tail
        ? UART_OK : UART_BUSY;
}

int uart_lin_configure(uart_port *p, uint8_t length, uint8_t classic) {
    if (length>8 || classic>1) return UART_INVALID;
    int rc=config_access(p,UART_XCAP_LIN_MASK);
    if (rc!=UART_OK) return rc;
    uint8_t value=length ? length | (classic<<UART_LINCFG_CLASSIC_SHIFT) : 0;
    p->write(p->ctx,UART_LINCFG,value);
    return p->read(p->ctx,UART_LINCFG)==value ? UART_OK : UART_BUSY;
}

/* Produces one PID and checksum without touching the UART. Diagnostics always
 * use the classic checksum. IDs 62 and 63 are reserved. */
int uart_lin_fields(uint8_t id, const uint8_t *data, size_t length,
                    uint8_t classic, uint8_t *pid, uint8_t *checksum) {
    if (id>61 || !data || !length || length>8 || (id>=60 && length!=8) ||
        classic>1 || !pid || !checksum || pid==checksum) return UART_INVALID;
    uint8_t p0=(id ^ (id>>1) ^ (id>>2) ^ (id>>4)) & 1;
    uint8_t p1=(1 ^ (id>>1) ^ (id>>3) ^ (id>>4) ^ (id>>5)) & 1;
    uint8_t protected_id=id | (p0<<6) | (p1<<7);
    unsigned sum=classic || id>=60 ? 0 : protected_id;
    for (size_t i=0;i<length;++i) {
        sum+=data[i];
        if (sum>=256) sum-=255;
    }
    *pid=protected_id;
    *checksum=(uint8_t)~sum;
    return UART_OK;
}

#include "uart_config.h"
#include <assert.h>
#include <stdio.h>
static uint8_t regs[256];
static int reject;
static int transfer(void *ctx, int wr, uint32_t reg, uint8_t *v) {
    assert(ctx == regs);
    if (reject) { *v=0; return 1; }
    if (wr) regs[reg]=*v;
    else *v=regs[reg];
    return 0;
}
int main(void) {
    uart_bus b={regs,transfer};
    uint8_t data=99;
    assert(uart_bus_byte(&b,0,7,&data)==UART_INVALID);
    assert(uart_bus_byte(&b,1,256,&data)==UART_INVALID);
    reject=1;
    assert(uart_bus_byte(&b,0,UART_RBR,&data)==UART_ACCESS_ERROR && data==99);
    reject=0;
    assert(uart_program_byte(&b,UART_SCR,171)==UART_OK);
#if UART_CFG_DIRECTION
    assert(!uart_auto_duplex(&b,1) && regs[0xe4]==5);
    assert(!uart_auto_duplex(&b,0) && !regs[0xe4]);
#endif
#if UART_CFG_SIR
    assert(!uart_optical(&b,0,8) && regs[0xe8]==30);
    assert(uart_optical(&b,1,1)==UART_INVALID);
#endif
#if UART_CFG_NINE
    assert(!uart_filter(&b,0x30,0xf0,0x65,3) && regs[0xf4]==3 && regs[0xec]==240 && regs[0xf0]==101);
    regs[UART_XMODE]=2;
    assert(uart_filter(&b,0,0,0,0)==UART_BUSY && regs[UART_XADDR]==0x30);
#endif
    puts("APB_DRIVER_PASS");
    return 0;
}

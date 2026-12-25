// The serial waveform driver and reference model are shared with the frame suite.
#include "bench.hpp"
#include "uart_safe.h"

struct Product : Bench {
    bool owned=false, reenter=false, bank=false, changed=false;
    int fail=0, skip=-1, attempts=0, skipped=0, prot=1;
    static int lock(void *context) {
        auto &p=*static_cast<Product*>(context);
        if (p.owned) return 1;
        p.owned=true;
        return 0;
    }
    static void unlock(void *context) {
        auto &p=*static_cast<Product*>(context);
        CHECK(p.owned);
        p.owned=false;
    }
    uart_device device{{this,transfer},lock,unlock,0};
    static int transfer(void *ctx,int write,uint32_t addr,uint8_t *v) {
        auto &p=*static_cast<Product*>(ctx);
        CHECK(p.owned);
        ++p.attempts;
        p.changed |= bool(write);
        if (p.attempts==p.fail) return 1;
        if (write && int(addr)==p.skip && (p.bank || addr==UART_RESET || addr>UART_FRAC)) {
            p.skipped++;
            return 0;
        }
        if (p.reenter && write && addr==UART_DLL) {
            p.reenter=false;
            CHECK(uart_safe_irq(&p.device,3)==UART_BUSY);
        }
        if (write && addr==UART_LCR) p.bank=*v & 128;
        if (write && addr==UART_RESET) p.bank=false;
        p.pfall();
        auto &d=p.d;
        d.pprot=p.prot; d.psel=1; d.penable=0; d.pwrite=write;
        d.paddr=addr; d.pstrb=write; d.pwdata=write ? *v : 0; d.eval();
        p.pfall();d.penable=1;d.eval();
        unsigned limit=160;
        while (!d.pready) { CHECK(limit-- && !d.pslverr);p.pfall(); }
        int err=d.pslverr;
        if (!write) *v=d.prdata;
        p.pfall();d.psel=d.penable=0;d.eval();
        return err;
    }
    void prepare() {
        CHECK(!owned);
        init({3},1024);
        attempts=fail=skipped=0;skip=-1;prot=1;
        bank=changed=reenter=false;
        device.recovery=0;
    }
    int action(unsigned op) {
        uart_rate rate{};
        rate.divisor=77;
        if (op==0) {
            int rc=uart_safe_init(&device,100000000,9600,3,0xc1,100,&rate);
            CHECK(rc ? rate.divisor==77 : rate.divisor*256u+rate.fraction==166667);
            return rc;
        }
        if (op==1) return uart_safe_flow(&device,3,UART_CFG_DEPTH-1);
        if (op==2) return uart_safe_normal(&device,2,0);
        if (op==3) return uart_safe_irq(&device,3);
        if (op==4) return uart_safe_reset(&device);
        return uart_safe_mode(&device,1,0,4);
    }
    void setup_action(unsigned op) {
        prepare();
        if (op==2 && UART_CFG_RS485) CHECK(action(5)==UART_OK);
        attempts=0;changed=false;
    }
    void errors() {
        for (unsigned op=0;op<(UART_CFG_RS485 ? 6u : 5u);op++) {
            setup_action(op);
            CHECK(action(op)==UART_OK && !owned && !device.recovery);
            int length=attempts;
            CHECK(length>0);
            if (op==1) CHECK(access(UART_TXMARK)==255u%UART_CFG_DEPTH &&
                             access(UART_TXMARK_H)==(UART_CFG_DEPTH-1)>>8);
            for (int pos=1;pos<=length;pos++) {
                setup_action(op);
                fail=pos;
                CHECK(action(op)==UART_ACCESS_ERROR);
                CHECK(!owned && attempts==pos && device.recovery==changed);
                if (changed) {
                    CHECK(uart_safe_irq(&device,3)==UART_NEEDS_RESET && attempts==pos);
                    CHECK(uart_safe_reset(&device)==0 && !device.recovery && !owned);
                    CHECK(access(UART_LCR)==0 && !d.rs485_de);
                    CHECK(action(0)==0);
                }
            }
            std::printf("fault,%u,%d\n",op,length);
        }
        for (int reg:{UART_DLL,UART_DLM,UART_FRAC}) {
            prepare();skip=reg;
            CHECK(action(0)==UART_VERIFY_ERROR && skipped==1 && device.recovery);
            CHECK(access(UART_LCR)==0x83);
            skip=UART_RESET;
            CHECK(uart_safe_reset(&device)==UART_VERIFY_ERROR && device.recovery);
            skip=-1;
            CHECK(uart_safe_reset(&device)==0 && !device.recovery);
        }
        prepare();reenter=true;
        CHECK(action(0)==0 && !reenter && !owned);
        CHECK(access(UART_IER)==0 && access(UART_SFCR)==0xc1);
        edges.clear();
        CHECK(uart_safe_put(&device,255)==0);
        advance(now+1500000000ULL);
        CHECK(edges.size()==2 && edges[1]-edges[0]==104160000);
        CHECK(uart_safe_irq(&device,1)==0);
        wr(UART_LCR,0x83);
        unsigned upper=access(UART_DLM);
        CHECK(action(3)==UART_BUSY && access(UART_DLM)==upper);
        wr(UART_LCR,3);
        CHECK(access(UART_IER)==1);
        prepare();
        CHECK(uart_safe_flow(&device,3,7)==0);
        prot=0;attempts=0;
        int rc=uart_safe_flow(&device,0,0);
        if (UART_CFG_PROTECTION)
            CHECK(rc==UART_ACCESS_ERROR && attempts==1 && access(UART_FLOW)==3 && access(UART_TXMARK)==7);
        else CHECK(!rc && !access(UART_FLOW) && !access(UART_TXMARK));
        std::printf("access,%d,%d\n",rc,attempts);
        prepare();
        uart_sample sample{0xa5,0x42};
        CHECK(uart_safe_get(&device,&sample)==UART_AGAIN && sample.data==0xa5 && sample.status==0x42);
        waveform({3},640000);src.frame(0xb1);finish_rx();
        CHECK(uart_safe_get(&device,&sample)==0 && sample.data==0xb1 && (sample.status&31)==1);
        CHECK(!device.recovery && !owned);
    }
    void protocols() {
        for (unsigned mode:{1,2,4,8,3,18,19,50,51}) {
            prepare();
            CHECK(access(UART_XCAP)==UART_XCAP_RESET && !access(UART_XMODE));
            unsigned mask=mode&15;
            int rc=uart_safe_mode(&device,mode,0x31,(mode&1)?4:0);
            if (mask & ~UART_XCAP_RESET) {
                CHECK(rc==UART_INVALID && !attempts);
                wr(UART_XMODE,mode);
                CHECK(!access(UART_XMODE) && !d.rs485_de && !d.rs485_re_n);
            } else {
                CHECK(!rc && access(UART_XMODE)==mode);
                CHECK(uart_safe_flow(&device,3,7)==UART_BUSY && !access(UART_TXMARK));
                CHECK(!uart_safe_normal(&device,2,0));
                CHECK(access(UART_FLOW)==2 && !access(UART_XMODE));
                CHECK(!d.rs485_de && !d.rs485_re_n);
            }
        }
#if UART_CFG_DIRECTION
        for (unsigned dir:{4,5}) {
            prepare();
            CHECK(!uart_safe_mode(&device,1,0,dir));
            CHECK(access(UART_XDIR)==dir);
            CHECK(!uart_safe_normal(&device,2,0));
            CHECK(!access(UART_XDIR) && !d.rs485_de && !d.rs485_re_n);
            d.sleep_req=1;advance(now+20000000);
            CHECK(d.sleep_ack);
        }
        prepare();CHECK(!action(5));skip=UART_XDIR;
        CHECK(action(2)==UART_VERIFY_ERROR && skipped==1 && device.recovery);
        CHECK(access(UART_XMODE)==1 && !access(UART_FLOW));
        prepare();CHECK(!action(5));
        wr(UART_XMODE,0);
        CHECK(uart_safe_flow(&device,2,0)==UART_BUSY);
        CHECK(!action(2) && !access(UART_XDIR) && !d.rs485_de);
#endif
        prepare();
        CHECK(!uart_safe_put(&device,0x55));
        CHECK(action(2)==UART_BUSY);
        std::printf("protocols,%u,9\n",UART_XCAP_RESET);
    }


    void wake(unsigned lcr,unsigned q,int phase,int ppm,int method,int jitter) {
        init({lcr},q);
        d.sleep_req=(method!=0);
        advance(now+20000000);
        CHECK(d.sleep_ack==(method!=0));
        d.wake_req=(method==2);
        advance(now+4*SCLK);
        if (method==2) CHECK(!d.sleep_ack && d.wake_pending);
        d.wake_req=0;
        waveform({lcr},Time(q)*625,phase%4,ppm);
        if (phase>=4) src.origin+=1250;
        src.train(RX);
        // Alternate shifts of internal bit boundaries. Keep the first edge fixed.
        if (jitter) for (size_t i=1;i<src.events.size();i++) {
            if (i&1) src.events[i].at+=jitter;
            else src.events[i].at-=jitter;
        }
        advance(src.origin+src.period);
        CHECK(!d.sleep_ack && d.wake_pending==(method!=0));
        d.sleep_req=0;
        finish_rx();
        std::printf("wake,%u,%u,%d,%d,%d,%d,%s\n",lcr,q,phase,ppm,method,jitter,drain().c_str());
    }
};

// Compiled against the same public pins and APB callbacks as the product sweep.
static void denied(Product &b,unsigned reg,uint8_t v) {
    CHECK(!b.owned);
    b.owned=true;
    CHECK(Product::transfer(&b,1,reg,&v));
    b.owned=false;
}

static void receive(Product &b,Bytes bytes) {
    b.waveform({3},640000);
    b.src.train(bytes);
    b.finish_rx();
}

// Fail each transaction in sequence. No callback, including readback, may
// follow an error. A possibly completed write requires explicit recovery.
template<class Setup,class Action>
static int sweep(Product &b,Setup setup,Action action) {
    auto start=[&]() {
        b.prepare();
        setup();
        b.attempts=0;
        b.changed=false;
    };
    start();
    CHECK(!action());
    int n=b.attempts;
    for (int i=1;i<=n;i++) {
        start();
        b.fail=i;
        CHECK(action()==UART_ACCESS_ERROR && b.attempts==i && !b.owned);
        CHECK(b.device.recovery==b.changed);
        if (b.changed) {
            CHECK(action()==UART_NEEDS_RESET && b.attempts==i);
            CHECK(!uart_safe_reset(&b.device) && !b.device.recovery);
            CHECK(!b.access(148) && !b.access(152) && !b.access(156) && !b.access(160));
            CHECK(!(b.access(252)&128));
        }
    }
    return n;
}

#if UART_CFG_INDEPENDENT_RTS
static int check_rts(Product &b) {
    b.prepare();
    auto mark=[&](unsigned n) { return uart_safe_rts_mark(&b.device,n); };
    CHECK(mark(UART_CFG_DEPTH)==UART_INVALID && b.attempts==0);
    CHECK(!mark(UART_CFG_DEPTH-1));
    CHECK(b.access(148)==((UART_CFG_DEPTH-1)&255) && b.access(152)==(UART_CFG_DEPTH-1)/256);
    denied(b,152,8);
    denied(b,152,(UART_CFG_DEPTH+255)/256);
    if (UART_CFG_DEPTH==128) denied(b,148,128);
    CHECK(b.access(148)==((UART_CFG_DEPTH-1)&255));
    b.wr(152,0);
    CHECK(b.access(152)==(UART_CFG_DEPTH-1)/256);
    b.wr(148,3);
    b.wr(UART_FCR,0x47);
    CHECK(!uart_safe_flow(&b.device,2,0));
    CHECK(!uart_safe_irq(&b.device,1));
    receive(b,{1,2});
    CHECK(!b.d.rts_n);
    receive(b,{3});
    CHECK(b.d.rts_n && !b.d.irq && b.d.dma_rx_req_n && !b.d.dma_rx_single_n);
    CHECK(!mark(0) && !b.d.rts_n);
    CHECK(!mark(3) && b.d.rts_n);
    CHECK(b.access(UART_RBR)==1 && !b.d.rts_n);
    b.wr(UART_FCR,0);
    receive(b,{4});
    CHECK(b.d.rts_n);
    b.wr(UART_RESET,0xa5);
    CHECK(!b.access(148) && !b.access(152));
    b.prepare();b.skip=148;
    CHECK(mark(5)==UART_VERIFY_ERROR && b.device.recovery);
    return sweep(b,[](){},[&](){return mark(UART_CFG_DEPTH-1);});
}
#endif

#if UART_CFG_DMA_MODES
static int check_dma(Product &b) {
    b.prepare();
    auto select=[&](unsigned mode) { return uart_safe_dma_mode(&b.device,mode); };
    CHECK(select(2)==UART_INVALID && !b.attempts);
    denied(b,156,2);
    CHECK(!b.access(156));
    receive(b,{0xf4});
    CHECK(!b.d.dma_rx_single_n && !b.d.dma_rx_req_n);
    CHECK(b.access(UART_RBR)==0xf4);
    CHECK(!b.d.dma_rx_single_n && !b.d.dma_rx_req_n);
    b.wr(UART_DMASA,1);
    CHECK(b.d.dma_rx_single_n && b.d.dma_rx_req_n);
    CHECK(!select(1));
    b.wr(UART_FCR,0x47);
    receive(b,{0x98});
    CHECK(!b.d.dma_rx_single_n && b.d.dma_rx_req_n);
    denied(b,156,0);
    CHECK(select(0)==UART_BUSY && b.access(156)==1);
    b.d.dma_rx_ack_n=0;b.advance(b.now+4*SCLK);
    CHECK(b.d.dma_rx_single_n);
    b.d.dma_rx_ack_n=1;b.advance(b.now+4*SCLK);
    CHECK(!b.d.dma_rx_single_n);
    b.wr(UART_FCR,1);
    CHECK(!b.d.dma_rx_req_n);
    CHECK(b.access(UART_RBR)==0x98);
    CHECK(b.d.dma_rx_req_n && b.d.dma_rx_single_n);
    b.wr(UART_HTX,1);
    CHECK(!b.d.dma_tx_req_n && !b.d.dma_tx_single_n);
    b.wr(UART_THR,2);
    CHECK(b.d.dma_tx_req_n && !b.d.dma_tx_single_n);
    for (unsigned i=1;i<UART_CFG_DEPTH;i++) b.wr(UART_THR,i);
    CHECK(b.d.dma_tx_req_n && b.d.dma_tx_single_n);
    b.wr(UART_FCR,5);
    CHECK(!b.d.dma_tx_req_n && !b.d.dma_tx_single_n);
    b.d.dma_tx_ack_n=0;b.advance(b.now+4*SCLK);
    CHECK(b.d.dma_tx_req_n && b.d.dma_tx_single_n);
    b.d.dma_tx_ack_n=1;b.advance(b.now+4*SCLK);
    CHECK(!b.d.dma_tx_req_n && !b.d.dma_tx_single_n);
    CHECK(!select(0) && !select(1));
    b.wr(UART_RESET,0xa5);
    CHECK(!b.access(156));
    b.prepare();b.skip=156;
    CHECK(select(1)==UART_VERIFY_ERROR && b.device.recovery);
    return sweep(b,[](){},[&](){return select(1);});
}
#endif

#if UART_CFG_AUTO_ADDRESS
static int check_address(Product &b) {
    auto start=[&](){return uart_safe_start9(&b.device,0xa6,0x31);};
    auto mode=[&](){CHECK(!uart_safe_mode(&b.device,2,0,0));};
    b.prepare();
    denied(b,160,5);
    CHECK(start()==UART_BUSY);
    CHECK(uart_safe_data9(&b.device,1)==UART_BUSY);
    b.wr(UART_FCR,0);
    mode();
    denied(b,160,5);
    CHECK(start()==UART_BUSY);
    b.wr(UART_FCR,7);
    b.wr(160,0x35);
    denied(b,160,0);
    denied(b,UART_TX9,0xf9);
    CHECK(b.access(160)==0x35 && (b.access(252)&128) && !b.access(UART_TXCOUNT));
    CHECK(uart_safe_data9(&b.device,1)==UART_BUSY);
#if UART_CFG_PROTECTION
    b.prot=0;
    denied(b,UART_THR,0x99);
    b.prot=1;
    CHECK((b.access(252)&128) && !b.access(UART_TXCOUNT));
#endif
    b.wr(UART_FCR,5);
    CHECK(!(b.access(252)&128) && !b.access(160));
    b.wr(160,0x48);
    b.wr(UART_XMODE,0);
    CHECK(!(b.access(252)&128) && !b.access(160));
    mode();
    b.wr(UART_HTX,1);
    b.edges.clear();
    CHECK(!start());
    denied(b,160,5);
    CHECK(!uart_safe_data9(&b.device,0x55));
    b.wr(UART_TX9,0x1c);
    CHECK(b.access(UART_TXCOUNT)==4 && b.edges.empty());
    b.wr(UART_HTX,0);
    const Time period=640000;
    b.advance(b.now+50*period);
    CHECK(b.d.uart_tx && !b.edges.empty() && (b.access(UART_FLAGS)&0x16)==6);
    // Check all transitions at 9N1, including the ninth bit and stop spacing.
    bool previous=true;
    unsigned bit=0,pos=0;
    auto emit=[&](bool level){
        if (level!=previous) {
            CHECK(pos<b.edges.size() && b.edges[pos]-b.edges.front()==bit*period);
            ++pos;
            previous=level;
        }
        ++bit;
    };
    for (unsigned word:{0x1a6,0x031,0x055,0x11c}) {
        emit(false);
        for (unsigned n=0;n<9;n++) emit(word>>n & 1);
        emit(true);
    }
    CHECK(pos==b.edges.size());
    b.prepare();mode();b.skip=160;
    CHECK(start()==UART_VERIFY_ERROR && b.device.recovery && !b.access(UART_TXCOUNT));
    return sweep(b,mode,start)+sweep(b,mode,[&](){return uart_safe_data9(&b.device,1);});
}
#endif

static void options(Product &b) {
    b.prepare();
    const unsigned cap=UART_CFG_INDEPENDENT_RTS | UART_CFG_DMA_MODES<<1 |
                       UART_CFG_AUTO_ADDRESS<<2 | UART_CFG_FAST_WAKE<<3;
    CHECK(b.access(252)==cap);
    b.wr(252,255);
    CHECK(b.access(252)==cap);
    int rts=0,dma=0,address=0;
#if UART_CFG_INDEPENDENT_RTS
    rts=check_rts(b);
#else
    b.wr(148,77);b.wr(152,1);
    CHECK(!b.access(148) && !b.access(152));
#endif
#if UART_CFG_DMA_MODES
    dma=check_dma(b);
#else
    b.wr(156,1);
    CHECK(!b.access(156));
#endif
#if UART_CFG_AUTO_ADDRESS
    address=check_address(b);
#else
    b.wr(160,119);
    CHECK(!b.access(160));
#endif
    std::printf("options,%u,%d,%d,%d\n",cap,rts,dma,address);
}

int main(int argc,char **argv) {
    Verilated::commandArgs(argc,argv);
    Product extra;
    options(extra);
    extra.d.final();
    Product b;
    b.errors();
    b.protocols();
    for (unsigned lcr:{3,27,10,7})
        for (unsigned q:{256,257,400,1024})
            for (int phase=0;phase<8;phase++)
                for (int ppm:{-30000,-20000,-10000,0,10000,20000,25000,30000,32500,35000,37500,40000})
                    for (int method=0;method<3;method++)
                        for (int jitter:{0,1000})
                            b.wake(lcr,q,phase,ppm,method,jitter);
    std::puts("PASS product");
    // Run the reference frame matrix with a fresh DUT and a fresh time origin.
    b.d.final();
    Bench ref;
    if (UART_XCAP_RESET==15) ref.cross();
    for (unsigned i=0;i<64;i++) {
        Format f{i};
        for (unsigned q:{256,257,400,1024,13889}) {
            ref.duplex(f,q);
            if (f.canonical()) ref.recovery(f,q);
        }
        if (f.canonical()) for (unsigned q:{256,257,400,1024}) ref.scan(f,q);
    }
    ref.d.final();
    std::puts("PASS formats");
}

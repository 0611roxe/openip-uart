// Independent pin-level APB master. Word indices below are local to the test.
// No generated testbench, private RTL signal, or result from an earlier run.
#include "Vuart_platform.h"
#include "uart_safe.h"
#include <algorithm>
#include <array>
#include <cstdlib>
#include <cstdio>
#include <vector>
#ifndef UART_CFG_AUTO_ADDRESS
#define UART_CFG_AUTO_ADDRESS 0
#define UART_CFG_INDEPENDENT_RTS 0
#define UART_CFG_DMA_MODES 0
#define UART_CFG_FAST_WAKE 0
#endif

constexpr unsigned N=UART_CFG_DEPTH, T=UART_CFG_TIMEOUT, P=UART_CFG_PROTECTION;
constexpr unsigned X=UART_CFG_RS485+2*UART_CFG_NINE+4*UART_CFG_SIR+8*UART_CFG_LIN;
constexpr unsigned O=UART_CFG_INDEPENDENT_RTS+2*UART_CFG_DMA_MODES+
                     4*UART_CFG_AUTO_ADDRESS+8*UART_CFG_FAST_WAKE;
constexpr unsigned CAP=(X&1)+2*UART_CFG_SIR+4*UART_CFG_NINE+8*(T>0)+16*P;
#define CHECK(c) do { if (!(c)) { std::fprintf(stderr,"FAIL %s:%d %s\n",__func__,__LINE__,#c);std::exit(1); } } while(0)

struct Test {
    Vuart_platform d;
    unsigned beats=0,failures=0,ticks=0,accepted=0,rejected=0,base=0;
    bool common=false,owned=false;
    int watch_direction=0;
    int legacy_errors=0;
    std::vector<unsigned> edges;
    Test() {
        d.psel=d.penable=d.pclk=d.sclk=d.pwrite=d.presetn=d.sresetn=0;
        d.pstrb=d.paddr=d.pwdata=d.test_en=d.sleep_req=d.wake_req=0;
        d.pprot=d.cts_n=d.ri_n=d.dcd_n=d.dsr_n=d.uart_rx=d.dma_rx_ack_n=d.dma_tx_ack_n=1;
#if UART_CFG_MBIST
        d.mbist_mode=d.mbist_start=0;
#endif
        d.eval();
    }
    // Equal clock periods with distinct rising edges. Latency differences
    // measure resource waits independently of bridge overhead.
    void cycle(unsigned count=1) {
        while (count--) {
            bool tx=d.uart_tx;
            d.pclk=1;d.eval();
            d.sclk=1;d.eval();
            d.pclk=0;d.eval();
            d.sclk=0;d.eval();
            ++ticks;
            if (d.uart_tx!=tx) {
                edges.push_back(ticks);
                if (watch_direction) CHECK(d.rs485_de && d.rs485_re_n==(watch_direction==4));
            }
        }
    }
    void reset(int side=0) {
        d.psel=d.penable=d.sleep_req=0;
        d.presetn=side==2; d.sresetn=side==1;
        d.dma_tx_ack_n=d.dma_rx_ack_n=d.uart_rx=d.cts_n=1;
        d.eval();cycle(4);
        CHECK(!d.pready && !d.pslverr && !d.irq && !d.rs485_de && d.uart_tx);
        d.presetn=d.sresetn=1;d.eval();cycle(12);
    }
    struct Response { unsigned value,err,wait; };
    Response access(unsigned a,bool write,unsigned data,unsigned strobes,unsigned prot=1) {
        d.paddr=a;d.pprot=prot;d.pstrb=strobes;d.pwdata=0x76543200u|(data&255);
        d.pwrite=write;d.psel=1;d.penable=0;d.eval();
        CHECK(!d.pready && !d.pslverr && !d.prdata);
        cycle();
        d.penable=1;d.eval();
        unsigned waits=0;
        while (!d.pready) {
            CHECK(!d.pslverr && !d.prdata && ++waits<T+35);
            cycle();
        }
        Response r{d.prdata,d.pslverr,waits};
        CHECK(r.value<256 && (!(write||r.err) || !r.value));
        cycle();
        d.penable=d.psel=0;d.eval();
        ++beats;
        failures+=r.err;
        if (common)
            std::printf("bus,%u,%d,%u,%u,%u,%u,%u,%u\n",a,write,data,strobes,prot,r.value,r.err,r.wait);
        return r;
    }
    unsigned beat(unsigned i,bool wr=false,unsigned v=0,bool err=false,unsigned extra=0) {
        auto r=access(i*4,wr,v,wr);
        if (!base) base=r.wait;
        if (r.err!=err || r.wait!=base+extra)
            std::fprintf(stderr,"word=%u wr=%d data=%u err=%u waits=%u base=%u\n",i,wr,v,r.err,r.wait,base);
        CHECK(r.err==err && r.wait==base+extra);
        return r.value;
    }
    void w(unsigned i,unsigned v,bool denied=false) { beat(i,true,v,denied); }
    void expect(unsigned i,unsigned value) {
        auto actual=beat(i);
        if (actual!=value) std::fprintf(stderr,"word=%u got=%u want=%u\n",i,actual,value);
        CHECK(actual==value);
    }
    void init(unsigned fifo=7) {
        w(16,165);w(3,131);w(1,0);w(0,4);w(13,0);w(3,3);w(2,fifo);
    }
    void defaults() {
        std::array<unsigned,64> expected{};
        expected[2]=1;expected[5]=expected[8]=0x60;expected[10]=7;
        expected[17]=0x55;expected[18]=0x12;expected[19]=255;expected[20]=N&255;
        expected[21]=N>>8;expected[25]=159;expected[26]=36;expected[43]=X;
        expected[52]=expected[53]=(X&1)?16:0;
        expected[59]=(X&2)?255:0;expected[62]=CAP;expected[63]=O;
        for (unsigned i=1;i<64;++i) expect(i,expected[i]);
        w(3,128);expect(0,0);expect(1,0);w(3,0);
        CHECK(!d.irq && d.uart_tx && !d.rs485_de && !d.rs485_re_n);
    }
    void malformed() {
        // All byte addresses, both directions. Include every nonzero read
        // strobe, every write without lane zero, and every denied protection.
        w(7,0x82);w(2,7);w(34,0xc3);w(0,0x65);w(35,0x5a);expect(34,1);
        unsigned start=beats;
        for (unsigned i=0;i<64;i++) {
            unsigned a=4*i;
            for (unsigned offset=1;offset<=3;++offset)
                for (unsigned wr:{0,1}) CHECK(access(a+offset,wr,165,wr).err);
            for (unsigned mask=1;mask<16;mask++) CHECK(access(a,0,0,mask).err);
            for (unsigned mask=0;mask<16;mask+=2) CHECK(!access(a,1,165,mask).err);
            for (unsigned prot=0;prot<8;prot++)
                if (P && prot!=1 && !(P==1 && prot==3))
                    for (unsigned wr:{0,1}) CHECK(access(a,wr,165,wr,prot).err);
        }
        unsigned matrix=beats-start;
        expect(7,0x82);expect(34,1);expect(11,1);expect(12,1);
        expect(9,0);expect(8,1);expect(9,0x5a);expect(36,0x65);
        expect(36,0);expect(12,0);expect(11,0);
        w(3,131);w(14,3);w(1,15);w(2,0);
        expect(3,0);expect(14,0);expect(1,0);expect(27,1);
        CHECK(!d.irq && d.dma_tx_req_n && d.dma_tx_single_n && d.dma_rx_req_n && d.dma_rx_single_n);
        w(34,0);expect(34,0);
        for (unsigned prot=0;prot<8;++prot) {
            bool allowed=(!P || prot==1 || (P==1 && prot==3));
            for (unsigned mask=0;mask<16;++mask) {
                w(7,0x27);
                CHECK(access(28,1,0x9d,mask,prot).err==!allowed);
                expect(7,allowed && (mask&1) ? 0x9d : 0x27);
                CHECK(access(28,0,0,0,prot).err==!allowed);
            }
        }
        std::printf("malformed,%u,%u\n",matrix,128);
    }
    void aliases() {
        init();
        w(1,2);expect(2,194);expect(2,193);w(1,0);
        w(0,0x88);w(3,0x83);expect(3,3);
        expect(2,199);
        CHECK(access(124,false,0,1).err);
        expect(2,199);expect(31,1);expect(2,193);
        cycle(800);w(1,0);expect(31,0);
        w(29,3);expect(27,193);w(28,0);expect(27,192);w(28,1);expect(27,193);
        w(1,9);w(32,1);w(1,0x34);w(0,0x7b);w(13,0x19);
        expect(8,0);expect(0,0x7b);expect(1,0x34);expect(13,0x19);w(32,0);
        expect(1,9);w(13,0xf2);expect(13,0x19);
        d.cts_n=0;cycle(12);CHECK(access(24,false,0,3).err);
        expect(6,17);expect(6,16);d.cts_n=1;cycle(12);expect(6,1);expect(6,0);
        // Busy cancellation must not leave a phantom transfer after reset.
        for (int side:{1,2}) for (int offset:{1,3,5,7}) {
            w(7,0xab);d.psel=1;d.penable=0;d.paddr=28;d.pwrite=1;
            d.pprot=d.pstrb=1;d.pwdata=0x45;cycle();d.penable=1;cycle(offset);
            CHECK(!d.pready);
            reset(side);expect(7,0);expect(3,0);
        }
    }
    void modes() {
        init();
        for (unsigned m=0;m<256;++m) {
            bool legal=(m==0) || ((m==1||m==2||m==3||m==4||m==8||m==18||
                                   m==19||m==50||m==51) && !(m&15&~X));
            w(45,0x40);w(44,m);
            expect(44,legal?m:0);expect(45,(!legal&&X)?64:0);
            if (legal) ++accepted; else ++rejected;
            w(44,0);expect(44,0);w(45,64);expect(45,0);
        }
        if (X) {
            unsigned m=X&-X;
            w(14,1);w(44,m);expect(44,0);expect(45,64);w(45,64);w(14,0);
            w(4,16);w(44,m);expect(44,0);expect(45,64);w(4,0);w(45,64);
            w(44,m);expect(44,m);
            w(3,0x83);expect(3,3);expect(45,64);w(45,0);expect(45,64);
            CHECK(access(180,1,64,14).err==0);expect(45,64);
            w(45,64);expect(45,0);
            w(14,3);expect(14,0);expect(45,64);
            w(58,0,true);w(59,0,true);w(61,0,true);w(44,0);w(45,64);
        }
        for (unsigned i=57;i<=61;i++) {
            bool enabled=i==57 ? (X&1) : i==58 ? (X&4) : (X&2);
            w(i,0,!enabled);expect(i,0);
        }
        w(57,6,true);w(58,32,true);w(61,4,true);
        if (X&1) {
            w(52,0);expect(52,16);expect(45,64);w(45,64);
            w(52,255);w(53,1);expect(52,255);expect(53,1);
        }
        if (X&8) {
            for (unsigned i=0;i<256;++i) {
                bool ok=i<32 && (i%16)<=8;
                w(54,0);w(54,i);expect(54,ok?i:0);expect(45,ok?0:64);w(45,64);
            }
        }
        std::printf("modes,%u,%u,%u\n",accepted,rejected,(X&8)?256:0);
    }
    void limits() {
        w(16,165);w(2,7);w(34,0xc3);
        for (unsigned i=0;i<N;++i) { w(0,i^0x36);w(35,i^0xaa); }
        expect(11,N&255);expect(12,N&255);
        w(0,0x55);w(35,0x44);
        expect(10,248);w(10,0);expect(10,248);w(10,16);expect(10,232);
        expect(5,3);expect(5,1);
        for (unsigned i=0;i<N;++i) {
            expect(36,(i^0x36)&255);
            if (i==0) {
                CHECK(access(32,0,0,1).err);expect(9,0);expect(8,1);expect(9,0xaa);
                expect(22,N>>8);expect(23,N>>8);
                expect(11,(N-1)&255);expect(12,(N-1)&255);
                expect(22,(N-1)>>8);expect(23,(N-1)>>8);
            } else expect(0,(i^0xaa)&255);
        }
        expect(8,96);expect(9,0);expect(0,0);
        w(0,0x13);w(35,0x32);w(34,0);expect(11,0);expect(12,0);
        beat(0,0,0,T!=0,T);
        init();w(41,1);if (X&2) w(44,2);
        for (unsigned i=0;i<N;++i) w(0,i);
        beat(0,1,89,T!=0,T);
        if (X&2) beat(47,1,1,T!=0,T);
        expect(10,T?192:208);expect(11,N&255);expect(22,N>>8);
        w(2,5);expect(10,71);expect(11,0);
        w(16,165);w(24,7);w(15,255);
        expect(15,(N-1)&255);expect(24,(N-1)>>8);
        w(15,1);expect(15,1);expect(24,0);
    }
    void serial(unsigned v,int mark=-1,bool bad=false) {
        d.uart_rx=0;cycle(64);
        for (int i=0;i<8;i++) {d.uart_rx=(v>>i)&1;cycle(64);}
        if (mark>=0) {d.uart_rx=mark;cycle(64);}
        d.uart_rx=!bad;cycle(64);d.uart_rx=1;cycle(96);
    }
    void aborts() {
        for (int side:{0,1,2}) {
            init();w(7,0x39);w(14,2);w(1,8);w(0,0);cycle(120);
            CHECK(!d.uart_tx);
            if (!side) w(16,165); else reset(side);
            CHECK(d.uart_tx);cycle(850);
            expect(3,0);expect(7,0);expect(10,7);expect(11,0);expect(12,0);
            CHECK(!d.irq && d.uart_tx && !d.rs485_de);
            init();d.uart_rx=0;cycle(90);d.uart_rx=1;
            if (!side) w(16,165); else reset(side);
            cycle(900);expect(5,96);expect(12,0);expect(8,96);expect(9,0);
        }
        if (X&1) {
            init();w(44,1);
            for (unsigned i=0;i<6;++i) {
                w(57,i);expect(57,i);
                CHECK(d.rs485_de==(i==1||i==3) && d.rs485_re_n==(i==2||i==3));
            }
            w(57,4);w(0,0);cycle(155);CHECK(d.rs485_de && !d.uart_tx);
            w(57,0,true);expect(57,4);w(16,165);CHECK(!d.rs485_de && !d.rs485_re_n && d.uart_tx);
        }
    }
    void status() {
        init();
        serial(0x91,-1,true);
        expect(12,1);CHECK(access(20,0,0,4).err);expect(5,0xe9);expect(5,0xe1);
        CHECK(access(32,0,0,4).err);expect(9,0);expect(8,0xe9);expect(9,0x91);
        expect(5,0x60);expect(8,0x60);expect(9,0);
        if (X&2) {
            w(46,0x67);w(61,1);w(60,0x29);w(44,50);
            serial(0x41,1);serial(0x22,0);expect(12,0);
            serial(0x29,1);serial(0x71,0);expect(12,2);expect(48,2);
            expect(8,97);expect(9,0x29);expect(48,1);
            expect(8,97);expect(9,0x71);expect(48,0);
            serial(255,1);expect(12,1);expect(48,2);w(2,3);
            expect(45,0);expect(48,0);expect(12,0);
            w(44,0);w(61,2);w(44,18);serial(0x67,1);serial(0x44,0);
            expect(12,1);expect(0,0x44);expect(45,2);w(44,0);expect(45,0);
        }
        if (X&4) {
            w(58,1);w(44,4);w(0,0x5e);cycle(1000);
            expect(12,1);expect(0,0x5e);w(44,0);w(58,0);
        }
        if (X&8) {
            w(54,1);w(44,8);
            d.uart_rx=0;cycle(14*64);d.uart_rx=1;cycle(96);
            serial(0x55);serial(0x80);serial(0x12);serial(0x6d);
            expect(55,1);expect(56,0x80);expect(12,3);
            w(55,2);expect(55,1);w(55,1);expect(55,0);
            w(2,3);w(44,0);expect(56,0);
        }
    }
    void options() {
        init();
        for (unsigned i=37;i<=40;++i) {
            if (!(O & (i<=38?1:i==39?2:4))) {w(i,255);expect(i,0);}
        }
        w(63,0xff);expect(63,O);
        if (O&1) {
            unsigned high=0,lo=0;
            for (unsigned i=0;i<=255;++i) {
                bool invalid=i*256>=N;
                w(38,i,invalid);expect(38,high);expect(37,lo);
                if (!invalid) {
                    CHECK(access(148,1,19,14).err==0);
                    CHECK(access(149,1,19,1).err);
                    w(37,77);expect(37,77);expect(38,i);high=i;lo=77;
                }
            }
            for (unsigned i=0;i<=255;++i) {
                w(37,i,i>=N);expect(37,std::min(i,N-1));expect(38,0);
            }
            w(38,(N-1)>>8);w(37,(N-1)&255);
            expect(38,(N-1)>>8);expect(37,(N-1)&255);
            w(38,(N-1)>>8);w(16,165);w(37,1);expect(38,0);expect(37,1);
        }
        init();
        if (O&2) {
            for (unsigned v=0;v<=255;++v) {
                w(39,v,v>1);expect(39,v?1:0);
            }
            w(32,1);w(39,0,true);w(32,0);expect(39,1);
            w(41,1);w(0,0x34);w(39,0,true);expect(39,1);
            w(2,5);w(41,0);
        }
        if (O&4) w(40,1,true);
        w(16,165);w(2,7);w(34,195);
        for (unsigned i=37;i<=40;++i) {
            w(i,1,O & (i<=38?1:i==39?2:4));expect(i,0);
        }
        w(16,165);defaults();
        if ((O&3)==3) {
            init(71);w(39,1);w(37,2);w(14,2);w(1,1);
            serial(1);CHECK(!d.rts_n && !d.dma_rx_single_n && d.dma_rx_req_n);
            serial(2);CHECK(d.rts_n && !d.irq && d.dma_rx_req_n);
            w(39,0,true);expect(39,1);w(29,0);
            CHECK(d.rts_n && !d.dma_rx_req_n && d.irq);
            expect(0,1);CHECK(!d.rts_n && !d.dma_rx_req_n && d.irq);
            expect(0,2);CHECK(!d.rts_n && d.dma_rx_req_n && !d.irq);
            w(14,0);w(39,0);expect(39,0);
        }
    }
    void prefix() {
        if (!(O&4)) return;
        init();w(41,1);w(44,2);
        for (unsigned address=0;address<256;address++) {
            w(40,address);expect(40,address);expect(63,O|128);
            w(40,0,true);w(47,0,true);
            CHECK(!access(0,1,0,14).err);expect(63,O|128);
            w(0,0x26);expect(63,O);expect(11,2);w(2,5);expect(40,0);
        }
        for (unsigned mode:{2,18,50,3,19,51}) {
            if ((mode&1) && !(X&1)) continue;
            for (unsigned dir:{4,5}) {
                if (!(mode&1) && dir==5) continue;
                init();if (O&2) w(39,1);
                w(44,mode);expect(44,mode);if (mode&1) w(57,dir);
                w(41,1);w(40,0xb2);expect(63,O|128);w(40,0x43,true);w(47,8,true);
                if (P) CHECK(access(0,1,0x34,1,0).err);
                w(2,3);expect(63,O|128);expect(40,0xb2);
                w(0,0x5a);w(0,0x23);expect(11,3);expect(63,O);w(40,0x65,true);
                if (O&2) CHECK(d.dma_tx_req_n && !d.dma_tx_single_n);
                watch_direction=(mode&1)?dir:0;
                edges.clear();w(41,0);cycle(2600);watch_direction=0;
                CHECK(!edges.empty() && d.uart_tx && !d.rs485_de && !d.rs485_re_n);
                bool prev=true;
                unsigned bit=0,pos=0;
                auto emit=[&](bool next){
                    if (prev!=next) {
                        CHECK(pos<edges.size() && edges[pos]-edges[0]==64*bit);
                        ++pos;
                    }
                    prev=next;++bit;
                };
                for (unsigned word:{0x1b2,0x05a,0x023}) {
                    emit(0);for(int b=0;b<9;b++) emit((word>>b)&1);emit(1);
                }
                CHECK(pos==edges.size());
                expect(11,0);expect(31,0);
                w(40,255);w(2,5);expect(40,0);expect(63,O);
                w(40,127);w(44,0);expect(40,0);expect(63,O);
                std::printf("prefix,%u,%u,%u\n",mode,(mode&1)?dir:0,pos);
            }
        }
        for (int side:{0,1,2}) {
            init();w(44,2);w(40,77);d.sleep_req=1;cycle(1200);
            CHECK(d.sleep_ack);expect(63,O|128);CHECK(d.wake_pending);
            d.sleep_req=0;cycle(6);
            if (side) reset(side); else w(16,165);
            defaults();
        }
    }
    static int lock(void* ctx) {
        auto b=static_cast<Test*>(ctx);
        if (b->owned) return 1;
        b->owned=true;return 0;
    }
    static void unlock(void* ctx) {
        auto b=static_cast<Test*>(ctx);CHECK(b->owned);b->owned=false;
    }
    static int checked(void* ctx,int wr,uint32_t a,uint8_t* v) {
        auto b=static_cast<Test*>(ctx);CHECK(b->owned);
        auto r=b->access(a,wr,wr?*v:0,wr);
        if (wr) ++b->writes;
        else *v=r.value ^ (a==252 ? b->flip&15 : a==76 ? b->flip&128 : 0);
        return r.err;
    }
    static void write8(void* ctx,uint32_t a,uint8_t v) {
        auto b=static_cast<Test*>(ctx);
        b->legacy_errors+=b->access(a,true,v,1).err;
    }
    static uint8_t read8(void* ctx,uint32_t a) {
        auto b=static_cast<Test*>(ctx);auto r=b->access(a,false,0,0);
        CHECK(!r.err);return r.value;
    }
    // HTX kept the whole transfer queued. Decode every physical TX edge.
    void drain9(unsigned depth,bool armed,unsigned count) {
        edges.clear();w(41,0);cycle((depth+2)*11*64);
        CHECK(!edges.empty() && d.uart_tx);
        unsigned bit=0,idx=0;
        bool prev=true;
        auto bitout=[&](bool next) {
            if (prev!=next) {
                CHECK(idx<edges.size() && edges[idx]-edges[0]==bit*64);
                ++idx;
            }
            prev=next;++bit;
        };
        for (unsigned i=0;i<depth;i++) {
            unsigned word=(armed && !i)?0x17d:((i-unsigned(armed))%251);
            bitout(false);for (unsigned j=0;j<=8;j++) bitout((word>>j)&1);
            bitout(true);
        }
        CHECK(idx==edges.size() && depth==count+unsigned(armed));expect(11,0);expect(22,0);
    }
    unsigned flip=0,writes=0;
    void capabilities(uart_device &dev) {
        reset();
        uart_rate rate{};
        for(unsigned mismatch:{1,2,4,8,128}) {
            flip=mismatch;writes=0;
            CHECK(uart_safe_init(&dev,100000000,1562500,3,1,0,&rate)==UART_UNSUPPORTED);
            CHECK(!writes && !owned && !dev.recovery);
            expect(3,0);
        }
        flip=0;
        CHECK(!uart_safe_init(&dev,100000000,1562500,3,1,0,&rate));
        CHECK(rate.divisor==4 && !rate.fraction);
        writes=0;
#if UART_CFG_INDEPENDENT_RTS
        flip=1;
        CHECK(uart_safe_rts_mark(&dev,0)==UART_UNSUPPORTED);
#endif
#if UART_CFG_DMA_MODES
        flip=2;
        CHECK(uart_safe_dma_mode(&dev,0)==UART_UNSUPPORTED);
#endif
#if UART_CFG_AUTO_ADDRESS
        w(44,2);
        flip=4;
        CHECK(uart_safe_start9(&dev,0,0)==UART_UNSUPPORTED);
        CHECK(uart_safe_data9(&dev,0)==UART_UNSUPPORTED);
        expect(11,0);expect(63,O);
#endif
        CHECK(!writes && !owned && !dev.recovery);
        flip=0;
        std::printf("capabilities,%u,5,0\n",O);
    }
    void armed_checks(uart_port &port,uint8_t *bytes) {
        CHECK(!legacy_errors);
        CHECK(uart_try_put(&port,7)==UART_BUSY);
        CHECK(uart_write_byte(&port,7,3)==UART_BUSY);
        CHECK(uart_put9(&port,7)==UART_BUSY);
        CHECK(uart_put9(&port,0x107)==UART_BUSY);
        uart_transfer t{};
        t.tx=bytes;t.tx_left=N;
        w(1,2);
        CHECK(uart_service(&port,&t)==UART_BUSY && t.tx_left==N && t.tx==bytes);
        expect(2,194);expect(2,193);w(1,0);
        expect(63,128+O);expect(11,0);expect(22,0);expect(10,71);
        CHECK(!legacy_errors);
        // The original owner can still use its one prefix, followed by N-1 payloads.
        w(0,0);
        size_t n=0;
        int rc=uart_send(&port,bytes+1,N-1,&n);
        CHECK(n==N-2 && (rc==UART_AGAIN || rc==UART_OK) && !legacy_errors);
        expect(63,O);expect(11,N&255);expect(22,N>>8);expect(10,192);
        drain9(N,true,N-1);
    }
    void clients() {
        uart_port port{this,read8,write8};
        uart_device dev{{this,checked},lock,unlock,0};
        capabilities(dev);
        init();w(41,1);w(0,0x68);w(3,131);expect(2,199);
        CHECK(!uart_safe_irq(&dev,0));expect(2,199);
        int rc=uart_safe_normal(&dev,0,0);
        unsigned after=beat(2);
        CHECK(after==199 && !dev.recovery);
        CHECK(uart_init(&port,100000000,1562500,3,1)==UART_BUSY);
        if (X) CHECK(uart_mode(&port,0,0)==UART_BUSY);
        expect(2,199);CHECK(beat(10)&128);expect(2,199);
        std::printf("busy,%d,%u,%u,%u\n",rc,after,beat(31),dev.recovery);
        CHECK(rc==UART_BUSY && !owned);
        expect(2,193);
        w(3,131);expect(2,199);
        uart_transfer irq{};
        CHECK(!uart_service(&port,&irq) && irq.cause==7 && irq.busy==1);
        expect(2,193);
        if (X&1) {
            init();CHECK(!uart_safe_mode(&dev,1,0,4));
            CHECK(!uart_safe_normal(&dev,2,0));CHECK(!d.rs485_de && !beat(57));
            init();w(44,1);w(57,4);w(44,0);
            CHECK(uart_safe_flow(&dev,2,0)==UART_BUSY && !d.rs485_de);
            w(14,2);CHECK(d.rs485_de && d.rs485_re_n);
            CHECK(!uart_safe_normal(&dev,2,0) && !d.rs485_de);
            std::printf("direction,1,0\n");
        }
        if (!(O&4)) return;
        for (int armed:{0,1}) {
            init();w(41,1);w(44,2);
            if (armed) w(40,0x7d);
            legacy_errors=0;
            std::vector<uint8_t> data(N);
            for(unsigned i=0;i<N;i++) data[i]=i%251;
            size_t sent=0;
            rc=uart_send(&port,data.data(),data.size(),&sent);
            unsigned used=beat(11);used+=beat(22)*256;
            std::printf("burst,%d,%d,%zu,%u,%d,%u\n",armed,rc,sent,used,legacy_errors,(beat(10)>>4)&1);
            if (armed) {
                CHECK(rc==UART_BUSY && !sent && !used);
                armed_checks(port,data.data());
            } else {
                CHECK(!rc && sent==N && used==N && !legacy_errors);
                drain9(used,false,N);
            }
            init();w(41,1);w(44,2);
            if (armed) w(40,0x7d);
            legacy_errors=0;
            rc=uart_put9(&port,0x142);
            CHECK(rc==(armed?UART_BUSY:UART_OK) && !legacy_errors && beat(11)==!armed);
            std::printf("manual,%d,%d,%u,%d,%u\n",armed,rc,beat(11),legacy_errors,beat(63)>>7);
        }
#if UART_CFG_AUTO_ADDRESS
        init();w(41,1);w(44,2);
        CHECK(uart_safe_start9(&dev,0x7d,0x5d)==0);
        for (unsigned i=0;i<N-2;i++) CHECK(uart_safe_data9(&dev,0x5d)==0);
        CHECK(uart_safe_data9(&dev,0x5d)==UART_AGAIN);
        expect(11,N&255);expect(22,N>>8);expect(10,192);
        CHECK(!dev.recovery && !owned);
        std::printf("bounded,%u\n",N-1);
#endif
    }
    void run() {
        reset();defaults();
        // Issuing a no-op write to a reserved address is not a capability probe.
        for (unsigned i:{37,38,39,40,63}) {
            bool enabled=(i==63?O!=0:bool(O & (i<=38?1:i==39?2:4)));
            if (!enabled) {w(i,0x7f);expect(i,0);}
        }
        common=true;
        malformed();aliases();modes();limits();status();aborts();
        common=false;options();prefix();clients();
        std::printf("done,%u,%u,%u,%u,%u,%u\n",N,X,O,beats,failures,base);
        d.final();
    }
};

#ifndef AUDIT_CLIENT
int main(int argc,char** argv) {
    Verilated::commandArgs(argc,argv);
    Test test;
    test.run();
    return 0;
}
#endif

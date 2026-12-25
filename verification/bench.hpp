// Black-box serial tests. Absolute time in ps. No internal tick or state.
#include "Vuart_platform.h"
#include "uart_config.h"
#include "uart_flow_checked.h"
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

using Time=uint64_t;
using Bytes=std::vector<uint8_t>;
constexpr Time SCLK=10000;
const Bytes RX{0x55,0x00,0xff,0xaa,0x81,0x7e};
const Bytes TX{0x00,0xff,0x43,0x5a,0x80,0x01,0xa7,0x20};

#define CHECK(x) do { if (!(x)) { \
    std::fprintf(stderr,"FAIL %s:%d %s\n",__func__,__LINE__,#x); \
    std::exit(1); } } while (0)

struct Format {
    unsigned lcr;
    unsigned bits() const { return 5+(lcr&3); }
    unsigned mask() const { return (1u<<bits())-1; }
    unsigned stop() const { return !(lcr&4) ? 2 : bits()==5 ? 3 : 4; } // half bits
    bool parity() const { return lcr&8; }
    bool checkbit(unsigned v) const {
        if (lcr&32) return !(lcr&16);
        bool p=!(lcr&16);
        for (unsigned i=0;i<bits();i++) p^=bool((v>>i)&1);
        return p;
    }
    unsigned length() const { return 2*(1+bits()+parity())+stop(); }
    bool canonical() const { return parity() || lcr<8; }
};

struct Pin {
    struct Change { Time at; bool level; };
    std::vector<Change> events;
    Format f;
    Time period,origin;
    int ppm;
    unsigned half=0;
    Time boundary(unsigned h) const {
        // Round absolute boundaries to 10 ps. Origin is deliberately off-clock.
        uint64_t denom=20ull*(1000000+ppm);
        return origin+10*((uint64_t(h)*period*1000000+denom/2)/denom);
    }
    void emit(bool level,unsigned n=2) {
        Time at=boundary(half);
        CHECK(at%10==7 && (events.empty() || at>events.back().at));
        events.push_back({at,level});
        half+=n;
    }
    void frame(unsigned v,bool pe=false,bool fe=false,bool short_stop=false) {
        emit(false);
        for (unsigned i=0;i<f.bits();i++) emit((v>>i)&1);
        if (f.parity()) emit(f.checkbit(v)^pe);
        emit(!fe,short_stop ? 2 : f.stop());
        if (fe) emit(true); // leave a high bit after a malformed stop
    }
    void train(const Bytes &seq) { for (auto v:seq) frame(v); }
};

struct Bench {
    Vuart_platform d;
    Time now=0,pnext=4000,snext=5000;
    Pin src{};
    size_t cursor=0;
    unsigned writes=0;
    bool drop_mark=false;
    std::vector<Time> edges;
    uart_port port{this,read,write};

    void advance(Time target) {
        CHECK(target>=now);
        for (;;) {
            Time rx=cursor<src.events.size() ? src.events[cursor].at : UINT64_MAX;
            Time t=std::min(std::min(pnext,snext),rx);
            if (t>target) break;
            CHECK(t>now);
            now=t;
            bool tx=d.uart_tx;
            if (t==rx) d.uart_rx=src.events[cursor++].level;
            if (t==pnext) { d.pclk^=1;pnext+=3000; }
            if (t==snext) { d.sclk^=1;snext+=5000; }
            d.eval();
            if (tx!=d.uart_tx) edges.push_back(t);
        }
        now=target;
    }
    void pfall() { advance(pnext+(d.pclk ? 0 : 3000)); }
    uint8_t access(unsigned a,bool wr=false,uint8_t v=0) {
        if (wr) writes++;
        if (drop_mark && wr && a==UART_TXMARK) return 0;
        pfall();
        d.pprot=1;d.psel=1;d.penable=0;d.pwrite=wr;
        d.paddr=a;d.pstrb=wr;d.pwdata=v;d.eval();
        CHECK(!d.pready && !d.pslverr);
        pfall();d.penable=1;d.eval();
        unsigned waited=0;
        while (!d.pready) {
            CHECK(!d.pslverr && ++waited<80);
            pfall();
        }
        CHECK(waited && !d.pslverr && d.prdata<256);
        uint8_t value=d.prdata;
        pfall();d.penable=0;d.psel=0;d.eval();
        return value;
    }
    static uint8_t read(void *ctx,uint32_t reg) {
        return static_cast<Bench*>(ctx)->access(reg);
    }
    static void write(void *ctx,uint32_t reg,uint8_t v) {
        static_cast<Bench*>(ctx)->access(reg,true,v);
    }
    void wr(unsigned reg,uint8_t v) { access(reg,true,v); }
    void waveform(Format f,Time period,unsigned phase=0,int ppm=0) {
        CHECK(cursor==src.events.size());
        src={};cursor=0;
        src.f=f;src.period=period;src.ppm=ppm;
        src.origin=(now/40000+4)*40000+137+phase*10000+phase*2500;
    }
    void init(Format f,unsigned q,unsigned phase=0,int ppm=0,unsigned fifo=1) {
        CHECK(cursor==src.events.size());
        d.presetn=d.sresetn=d.psel=d.penable=0;
        d.sleep_req=d.test_en=d.wake_req=0;
        d.dma_tx_ack_n=d.dma_rx_ack_n=d.uart_rx=1;
        d.cts_n=d.ri_n=d.dsr_n=d.dcd_n=1;
#if UART_CFG_MBIST
        d.mbist_mode=d.mbist_start=0;
#endif
        d.eval();
        advance((now/120000+2)*120000+100);
        d.presetn=d.sresetn=1;d.eval();advance(now+90000);
        uart_rate rate{};
        unsigned baud=q==13889 ? 115200 : (1600000000u+q/2)/q;
        CHECK(uart_init_checked(&port,100000000,baud,f.lcr,fifo,100,&rate)==UART_OK);
        CHECK(rate.divisor*256u+rate.fraction==q && access(UART_LCR)==f.lcr);
        edges.clear();
        waveform(f,Time(q)*625,phase,ppm);
    }
    void finish_rx() {
        advance(src.boundary(src.half+28));
        CHECK(cursor==src.events.size() && d.uart_rx);
    }
    std::string drain() {
        unsigned n=uart_rx_count(&port);
        std::string result;
        CHECK(n<=UART_CFG_DEPTH);
        while (n--) {
            uint8_t v=0,st=0;
            int rc=uart_try_get(&port,&v,&st);
            CHECK((st&1) && !(st&2) && rc==((st&0x1e)?UART_LINE:UART_OK));
            char buf[8];
            std::snprintf(buf,sizeof buf,"%02x%02x",v,st&0x1e);
            result+=buf;
        }
        CHECK(uart_rx_count(&port)==0);
        return result.empty()?"-":result;
    }
    void push(const Bytes &words) {
        size_t n=0;
        CHECK(uart_send(&port,words.data(),words.size(),&n)==UART_OK && n==words.size());
    }
    // Check the entire pin trace, including start-to-start spacing. A fractional
    // divider places any edge within one reference clock of its ideal time.
    Time trace(Format f,Time period,const Bytes &data) {
        CHECK(!edges.empty() && d.uart_tx);
        bool old=true;
        size_t pos=0;
        Time worst=0;
        unsigned h=0;
        auto bit=[&](bool high,unsigned width) {
            if (old!=high) {
                CHECK(pos<edges.size());
                Time actual=2*(edges[pos++]-edges[0]);
                Time ideal=h*period;
                Time delta=actual>ideal ? actual-ideal : ideal-actual;
                if (delta>=2*SCLK) {
                    std::fprintf(stderr,"edge LCR=%u period=%llu half=%u got=%llu want=%llu\n",
                                 f.lcr,(unsigned long long)period,h,(unsigned long long)actual,
                                 (unsigned long long)ideal);
                }
                CHECK(delta<2*SCLK);
                worst=std::max(worst,delta);
                old=high;
            }
            h+=width;
        };
        for (auto v:data) {
            bit(false,2);
            for (unsigned i=0;i<f.bits();i++) bit((v>>i)&1,2);
            if (f.parity()) bit(f.checkbit(v),2);
            bit(true,f.stop());
        }
        CHECK(pos==edges.size());
        return worst; // half-ps units
    }
    void duplex(Format f,unsigned q) {
        init(f,q);
        wr(UART_HTX,1);
        push(TX);
        CHECK(edges.empty() && uart_tx_count(&port)==TX.size());
        waveform(f,Time(q)*625);
        src.train(RX);
        wr(UART_HTX,0);
        advance(src.boundary(f.length()*(TX.size()+2)));
        CHECK(!edges.empty() && edges.front()<src.boundary(src.half) && edges.back()>src.origin);
        Time worst=trace(f,src.period,TX);
        CHECK(!uart_tx_count(&port));
        std::printf("duplex,%u,%u,%zu,%llu,%s\n",f.lcr,q,edges.size(),
                    (unsigned long long)worst,drain().c_str());
    }
    void recovery(Format f,unsigned q) {
        init(f,q);
        if (f.parity()) {
            src.frame(0x55,true);src.frame(0xa2,true);src.frame(0x9c);
        }
        src.frame(0xf3,false,true);src.frame(0x25);
        if (f.parity()) src.frame(0x8d,true,true);
        src.emit(false,3*f.length());src.emit(true,4);
        src.frame(0x5b);src.frame(0xac);
        finish_rx();
        std::printf("errors,%u,%u,0,0,%s\n",f.lcr,q,drain().c_str());
        if (f.stop()>2) {
            init(f,q);
            for (auto v:RX) src.frame(v,false,false,true);
            finish_rx();
            std::printf("short,%u,%u,0,0,%s\n",f.lcr,q,drain().c_str());
        }
    }
    void scan(Format f,unsigned q) {
        for (unsigned phase=0;phase<4;phase++) {
            for (int ppm=-100000;ppm<=100000;ppm+=10000) {
                init(f,q,phase,ppm);
                src.train(RX);finish_rx();
                std::printf("rate,%u,%u,%u,%d,%s\n",f.lcr,q,phase,ppm,drain().c_str());
            }
        }
    }

    void cts(unsigned q,unsigned release_half) {
        Format f{27}; // 8E1
        init(f,q);
        CHECK(uart_flow_checked(&port,3,1)==UART_OK && access(UART_FLOW)==3);
        push({0x96,0x23,0xd8});
        advance(now+src.period*15);
        CHECK(edges.empty() && uart_tx_count(&port)==3);
        d.cts_n=0;d.eval();
        for (int i=0;edges.empty() && i<32;i++) advance(now+src.period/4);
        CHECK(!edges.empty());
        advance(edges[0]+src.period*release_half/2);
        d.cts_n=1;d.eval();
        // Try a mode change while data is in flight or pending behind CTS.
        CHECK(uart_mode(&port,1,0)==UART_BUSY);
        waveform(f,Time(q)*625);
        src.frame(0xa6,true);src.frame(0x5d);
        finish_rx();
        CHECK(d.rts_n && uart_tx_count(&port)==2);
        trace(f,src.period,{0x96});
        CHECK(drain()=="a6045d00" && !d.rts_n);
        edges.clear();d.cts_n=0;d.eval();
        advance(now+src.period*28);
        trace(f,src.period,{0x23,0xd8});
        CHECK(!uart_tx_count(&port));
        std::printf("cts,27,%u,%u,0,a6045d00\n",q,release_half);
    }
    void rts(unsigned sel) {
        unsigned depth=UART_CFG_DEPTH;
        unsigned limit=sel==0 ? 1 : sel==1 ? depth/4 : sel==2 ? depth/2 : depth-2;
        Format f{3};
        init(f,256,0,0,1+(sel<<6));
        CHECK(uart_flow_checked(&port,2,0)==UART_OK);
        waveform(f,160000);
        for (unsigned i=1;i<limit;i++) src.frame(i*29);
        finish_rx();
        CHECK(!d.rts_n && uart_rx_count(&port)==limit-1);
        waveform(f,160000);
        src.frame(0xe5,false,true);
        finish_rx();
        CHECK(d.rts_n && uart_rx_count(&port)==limit);
        for (unsigned i=1;i<=limit;i++) {
            uint8_t v=0,st=0;
            int rc=uart_try_get(&port,&v,&st);
            CHECK(rc==(i==limit?UART_LINE:UART_OK));
            CHECK(v==(i==limit?0xe5:(i*29)&255) && (st&0x1e)==(i==limit?8:0));
            CHECK(!d.rts_n);
        }
        CHECK(uart_rx_count(&port)==0);
        std::printf("rts,3,256,%u,%u,e508\n",sel,limit);
    }
    void modes(unsigned mode) {
        Format f{3};
        init(f,1024);
        CHECK(uart_flow_checked(&port,3,0)==UART_OK);
        CHECK(uart_mode(&port,mode,0)==UART_INVALID);
        wr(UART_XMODE,mode);
        CHECK(!access(UART_XMODE) && (access(UART_XSTAT)&0x40));
        CHECK(uart_flow_checked(&port,0,0)==UART_OK);
        CHECK(uart_mode(&port,mode,0)==UART_OK);
        // Characterize the shipped helper's return and both side effects.
        unsigned before=writes;
        CHECK(uart_flow_checked(&port,3,7)==UART_BUSY);
        CHECK(writes==before && !access(UART_FLOW) && !access(UART_TXMARK));
        CHECK(!(access(UART_XSTAT)&0x40));
        int rc=uart_flow(&port,3,7);
        unsigned flow=access(UART_FLOW),mark=access(UART_TXMARK),reject=access(UART_XSTAT)&0x40;
        CHECK(!flow && reject && access(UART_XMODE)==mode);
        wr(UART_XSTAT,0x40);
        CHECK(!(access(UART_XSTAT)&0x40));
        waveform(f,640000);
        if (mode==8) {
            src.emit(false,26);src.emit(true);src.frame(0x51);
            finish_rx();
            uint32_t value=0;
            CHECK((access(UART_XSTAT)&0x14)==0x14 && uart_lin_rate(&port,&value)==UART_AGAIN);
            wr(UART_XSTAT,0x1c);
            waveform(f,640000);
            src.emit(false,26);src.emit(true);src.frame(0x55);
            finish_rx();
            CHECK(uart_lin_rate(&port,&value)==UART_OK && value==1024);
            drain(); // discard raw header samples before switching
        } else {
            if (mode==1) {
                src.frame(0xf3,false,true);src.frame(0x53);
            } else if (mode==2) {
                src.f={43}; // mark parity encodes a set ninth bit
                src.frame(0xf3,false,true);src.frame(0x53);
            } else {
                // Short active-low optical pulses encode zero.
                for (unsigned i=0;i<10;i++) {
                    if (i==9 || (i && ((0x53>>(i-1))&1))) src.emit(true);
                    else {
                        src.events.push_back({src.boundary(src.half),false});
                        src.events.push_back({src.boundary(src.half)+120000,true});
                        src.half+=2;
                    }
                }
            }
            finish_rx();
            CHECK(uart_mode(&port,0,0)==UART_BUSY);
            wr(UART_XMODE,0);
            CHECK(access(UART_XMODE)==mode && (access(UART_XSTAT)&0x40));
            if (mode==2) {
                uint16_t v=0;
                uint8_t st=0;
                // A framing error invalidates the address mark in the RX queue.
                CHECK(uart_get9(&port,&v,&st)==UART_LINE && v==0xf3 && (st&0x1e)==8);
                CHECK(uart_get9(&port,&v,&st)==UART_OK && v==0x153);
            } else CHECK(drain()==(mode==1 ? "f3085300" : "5300"));
        }
        CHECK(uart_mode(&port,0,0)==UART_OK);
        CHECK(uart_flow_checked(&port,3,0)==UART_OK && access(UART_FLOW)==3 && !access(UART_TXMARK));
        waveform(f,640000);src.frame(0x5c);finish_rx();
        CHECK(d.rts_n && drain()=="5c00" && !d.rts_n);
        std::printf("mode,3,1024,%u,%d,%02x%02x%02x\n",mode,rc,flow,mark,reject);
    }
    void cross() {
        for (unsigned mode:{1,2,4,8}) modes(mode);
        for (unsigned q:{256,257,400,1024})
            for (unsigned h:{1,9,19}) cts(q,h);
        for (unsigned level=0;level<4;level++) rts(level);
        init({3},256);
        uart_rate r{};
        CHECK(uart_init_checked(&port,100000000,6250001,3,1,100,&r)==UART_INVALID);
        CHECK(uart_init_checked(&port,100000000,0,3,1,100,&r)==UART_INVALID);
        CHECK(uart_flow_checked(nullptr,1,0)==UART_INVALID);
        unsigned before=writes;
        CHECK(uart_flow_checked(&port,4,0)==UART_INVALID);
        CHECK(uart_flow_checked(&port,3,UART_CFG_DEPTH)==UART_INVALID && writes==before);
        CHECK(uart_flow_checked(&port,3,UART_CFG_DEPTH-1)==UART_OK);
        drop_mark=true;
        CHECK(uart_flow_checked(&port,0,0)==UART_BUSY);
        drop_mark=false;
        uart_reset(&port);wr(UART_FCR,7);wr(UART_FTEST,0xc3);
        before=writes;
        CHECK(access(UART_FTEST)==1 && uart_flow_checked(&port,1,1)==UART_BUSY && writes==before);
        std::puts("sdk,3,256,0,0,checked");
        std::puts("bounds,3,256,0,0,invalid");
    }
};

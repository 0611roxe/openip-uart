`timescale 1ns/1ps
// OpenIP word-spaced profile. APB and serial tick share clk.
// APB4 aligned accesses. Register effects only on successful completion.
module uart_ip #(parameter integer AW=7, parameter bit VOTE=1,
    parameter bit DMA=1, MODEM=1, AUTO_FLOW=1, FRACTIONAL=1,
    parameter integer APB_WIDTH=32, SYNC_STAGES=2, DMA_RESET=0,
    parameter bit DMA_LOW=1, FIFO_TEST=0, SHADOW=0, GATE=0,
    parameter bit RS485=0, NINE=0, SIR=0, LIN=0) (
    input wire ref_clk, input wire [APB_WIDTH/8-1:0] pstrb, input wire [2:0] pprot,
    output wire rs485_de,rs485_re_n,
    input wire clk, resetn, psel, penable, pwrite,
    input wire [7:0] paddr, input wire [APB_WIDTH-1:0] pwdata,
    output wire [APB_WIDTH-1:0] prdata, output wire pready, pslverr,
    input wire uart_rx, output wire uart_tx, irq, baud_tick, tx_idle, rx_idle,
    input wire cts_n, dsr_n, ri_n, dcd_n,
    output wire rts_n, dtr_n, out1_n, out2_n,
    input wire dma_tx_ack_n, dma_rx_ack_n,
    output wire dma_tx_req_n, dma_tx_single_n, dma_rx_req_n, dma_rx_single_n
);
    // AW=1 selects a single holding register, with no FIFO RAM.
    localparam HAS_FIFO = AW!=1;
    localparam [AW:0] DEPTH=HAS_FIFO ? {1'b1,{AW{1'b0}}} : 0;
    if ((AW!=1 && (AW<4 || AW>11)) || (AW==1 && FIFO_TEST)) begin : bad_depth
        initial $fatal(1,"unsupported UART FIFO depth");
    end
    if ((APB_WIDTH!=8 && APB_WIDTH!=16 && APB_WIDTH!=32) ||
        SYNC_STAGES<2 || SYNC_STAGES>4 || DMA_RESET<0 || DMA_RESET>2 ||
        (!DMA && (DMA_RESET!=0 || !DMA_LOW))) begin : bad_interface
        initial $fatal(1,"invalid UART interface configuration");
    end
    wire rst=~resetn;
    wire [5:0] a=paddr[7:2];
    wire [7:0] wd=pwdata[7:0];
    wire wr,rd,locked,duplex,ir_qualified;
    wire [4:0] irctrl;
    wire [7:0] mask,second,feature_data;
    wire [1:0] filter_ctl;
    reg [7:0] lcr, scratch;
    reg [4:0] mcr;
    reg [3:0] ier;
    reg [1:0] level;
    reg multi, halt, busy_irq;
    reg [15:0] divisor;
    reg [16:0] phase;
    reg [7:0] fraction, residue;
    reg [1:0] flow;
    reg [AW-1:0] tx_level;
    wire [8:0] sum={1'b0,residue}+{1'b0,fraction};
    wire soft_reset=wr && a==16 && wd==8'ha5;
    wire tx_lost;
    wire clear_tx_lost=wr && a==10 && wd[4];
    wire [AW:0] nt, nr;
    wire receiving, in_frame;
    reg [9:0] timeout_count;
    wire [10:0] head;
    wire rx_error, overflow, arrival, ser_tx;
    wire dlab=lcr[7], loop_en=mcr[4];
    reg testing;
    wire enter_test,exit_test;
    wire test_push=testing && wr && a==35;
    wire test_pop=testing && rd && a==36;
    wire [7:0] test_head;
    localparam [3:0] FEATURES={LIN,SIR,NINE,RS485};
    reg [5:0] mode;
    wire optical,ir_rx;
    wire rs=RS485 && mode[0];
    wire nine=NINE && mode[1];
    wire sir=SIR && mode[2];
    wire lin=LIN && mode[3];
    wire extended=|mode;
    wire marked=nine && a==47;
    wire put=wr && (a==0 || marked) && !dlab;
    wire selected,head_mark;
    reg captured_mark;
    reg [7:0] own_addr;
    // TAKE returns the status of exactly the entry captured into RXDATA.
    wire take=rd && a==8 && !dlab;
    wire pop=(rd && a==0 && !dlab) || take;
    reg [7:0] captured;
    wire clear_lsr=(rd && a==5) || take;
    reg [3:0] tx_high,rx_high;
    reg [2:0] staged_mark;
    wire [10:0] next_mark={staged_mark,wd};
    wire [11:0] tx_used=12'(nt),rx_used=12'(nr),capacity=12'(DEPTH);
    wire [10:0] current_mark=11'(tx_level);
    wire config_write=wr && !testing;
    wire ctl=config_write && (a==2 || (SHADOW && a==28));
    wire clear_rx=ctl && a==2 && wd[1];
    wire clear_tx=ctl && a==2 && wd[2];
    wire flush_rx=soft_reset || exit_test || clear_rx || (ctl && (HAS_FIFO && wd[0])!=multi);
    wire flush_tx=soft_reset || exit_test || clear_tx || (ctl && (HAS_FIFO && wd[0])!=multi);
    // High bytes are private snapshots. Serialize readers of each pair.
    always @(posedge clk or negedge resetn)
        if (!resetn) begin tx_high<=0; rx_high<=0; staged_mark<=0; end
        else if (soft_reset) begin tx_high<=0; rx_high<=0; staged_mark<=0; end
        else begin
            if (rd && a==11) tx_high<=tx_used[11:8];
            if (rd && a==12) rx_high<=rx_used[11:8];
            if (config_write && a==24 && AW>8) staged_mark<=wd[2:0];
            if (config_write && a==15) staged_mark<=0;
        end
    wire tick=(divisor!=0 && phase==1);
    wire dl_write=wr && dlab && (a==0 || a==1 || (FRACTIONAL && a==13));
    wire data_ready=nr!=0;
    wire empty=nt==0;
    always @(posedge clk or negedge resetn)
        if (!resetn) captured<=0;
        else if (soft_reset) captured<=0;
        else if (flush_rx) captured<=0;
        else if (take) captured<=data_ready ? head[10:3] : 0;
    wire driving,rs_ready;
    wire lin_lock,lin_search,lin_break,lin_error,lin_update;
    wire [23:0] measured_rate;
    reg [2:0] lin_flags;
    reg [7:0] lead_ticks,tail_ticks;
    wire guard_write=RS485 && wr && (a==52 || a==53);
    wire guard_ok=!extended && !testing && wd!=0;
    always @(posedge clk or negedge resetn)
        if (!resetn) begin lead_ticks<=16; tail_ticks<=16; end
        else if (soft_reset) begin lead_ticks<=16; tail_ticks<=16; end
        else if (guard_write && guard_ok) begin
            if (a==52) lead_ticks<=wd;
            else tail_ticks<=wd;
        end
    reg [4:0] frame_cfg;
    wire frame_write=LIN && wr && a==54;
    wire frame_ok=!extended && !testing && wd[7:5]==0 && wd[3:0]<=8;
    always @(posedge clk or negedge resetn)
        if (!resetn) frame_cfg<=0;
        else if (soft_reset) frame_cfg<=0;
        else if (frame_write && frame_ok) frame_cfg<=wd[4:0];
    wire frame_active;
    wire [6:0] frame_events;
    wire [7:0] frame_pid;
    wire [10:0] incoming;
    wire busy=frame_active || lin_search || lin_update || driving || in_frame || receiving || arrival || data_ready ||
              (!empty && divisor!=0 && !dlab);
    uart_access #(.TIMEOUT(8),.PROTECTION(2)) access_unit(
        .clk(ref_clk),.resetn,.psel,.penable,.pwrite,.paddr,.pprot,.lane0(pstrb[0]),.strobed(|pstrb),
        .dlab,.testing,.nine,.no_space(multi ? nt==DEPTH : !empty),.no_data(!data_ready),
        .locked,.pready,.pslverr,.wr,.rd);
    uart_features #(.DIR(1),.SIR(SIR),.NINE(NINE),.TIMEOUT(8),.PROTECTION(2)) features(
        .clk,.resetn,.soft_reset,.wr,.busy,.testing,.extended,.empty,.break_on(lcr[6]),
        .word_index(a),.wd,.rs,.driving,.rts_n,.locked,.duplex,.rs485_de,.rs485_re_n,
        .irctrl,.mask,.second,.filter_ctl,.data(feature_data));
    uart_ir_input ir_front(
        .clk(ref_clk),.resetn,.enabled(sir && irctrl[1] && !irctrl[0]),.pin(uart_rx),
        .minimum_minus_one(irctrl[4:2]),.pulse_n(ir_qualified));
    assign enter_test=FIFO_TEST && !testing && wr && a==34 && wd==8'hc3 &&
                      !busy && empty && multi && !dlab && !lcr[6] && divisor==0;
    assign exit_test=testing && wr && a==34 && wd==0;
    always @(posedge clk or negedge resetn)
        if (!resetn) testing<=0;
        else if (!FIFO_TEST || soft_reset || exit_test) testing<=0;
        else if (enter_test) testing<=1;
    // Change framing only with an idle line and empty queues. Disabled
    // builds retain the reserved read-zero/write-ignore behaviour.
    wire mode_write=wr && a==44 && |FEATURES;
    wire addr_write=wr && a==46 && NINE;
    wire compatible=!(|(wd[3:0] & ~FEATURES)) && wd[7:6]==0 && (!wd[4] || wd[1]) && (!wd[5] || wd[4]) &&
                    !(wd[3] && |wd[2:0]) && !(wd[2] && |wd[1:0]);
    wire can_switch=!testing && !busy && empty && !dlab && !lcr[6] &&
                    (wd==0 || (lcr==3 && !loop_en && flow==0 && divisor!=0));
    wire change_mode=mode_write && compatible && can_switch;
    wire bad_config=(frame_write && !frame_ok) || (guard_write && !guard_ok) ||
                    (addr_write && (extended || testing)) || (mode_write && !change_mode) ||
                    (extended && config_write &&
                     ((a==3 && (wd[7] || wd[5:0]!=3 || (wd[6] && !rs))) ||
                      (a==4 && wd[4]) || (a==14 && |wd[1:0]) ||
                      (SHADOW && ((a==30 && !rs && wd[0]) || ((a==32 || a==33) && wd[0])))));
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin own_addr<=0; captured_mark<=0; end
        else if (soft_reset) begin own_addr<=0; captured_mark<=0; end
        else begin
            if (addr_write && !extended && !testing) own_addr<=wd;
            if (flush_rx) captured_mark<=0;
            else if (take) captured_mark<=nine && data_ready && head_mark;
        end
    end
    always @(posedge clk or negedge resetn) begin
        if (!resetn) lin_flags<=0;
        else if (!LIN || soft_reset || change_mode) lin_flags<=0;
        else lin_flags<=(lin_flags & ~(wr && a==45 ? wd[4:2] : 3'b0)) |
                        {lin_error,lin_update,lin_break};
    end
    reg rejected;
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin mode<=0; rejected<=0; end
        else if (soft_reset) begin mode<=0; rejected<=0; end
        else begin
            if (change_mode) mode<=wd[5:0];
            if (bad_config) rejected<=1;
            else if (wr && a==45 && wd[6]) rejected<=0;
        end
    end
    wire write_bank=SHADOW && !extended && config_write && a==32;
    wire blocked=config_write && (a==3 || write_bank) && busy;
    assign baud_tick=tick;
    wire [15:0] new_div=a==0 ? {divisor[15:8],wd} : a==1 ? {wd,divisor[7:0]} : divisor;
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin
            lcr<=0; scratch<=0; mcr<=0; ier<=0; level<=0;
            multi<=0; halt<=0; busy_irq<=0; divisor<=0; phase<=0;
            fraction<=0; residue<=0; flow<=0; tx_level<=0;
        end
        else if (soft_reset) begin
            lcr<=0; scratch<=0; mcr<=0; ier<=0; level<=0;
            multi<=0; halt<=0; busy_irq<=0; divisor<=0; phase<=0;
            fraction<=0; residue<=0; flow<=0; tx_level<=0;
        end else begin
            // One carry inserts exactly one extra clk between sample enables.
            if (lin_update && lin) begin
                divisor<=measured_rate[23:8]; fraction<=measured_rate[7:0];
                phase<={1'b0,measured_rate[23:8]}; residue<=0;
            end else if (dl_write) begin
                divisor<=new_div; phase<={1'b0,new_div}; residue<=0;
                if (FRACTIONAL && a==13) fraction<=wd;
            end else if (tick) begin
                phase<={1'b0,divisor}+{16'b0,sum[8]};
                residue<=sum[7:0];
            end
            else if (phase!=0) phase<=phase-1'b1;
            if (config_write && a==1 && !dlab) ier<={MODEM && wd[3],wd[2:0]};
            if (ctl) multi<=HAS_FIFO && wd[0];
            if (config_write && HAS_FIFO) begin
                if (a==2) level<=wd[7:6];
                if (SHADOW && a==29) level<=wd[1:0];
            end
            if (config_write && a==3 && !bad_config) lcr<=busy ? {lcr[7],wd[6],lcr[5:0]} : wd;
            if (config_write && a==4 && !bad_config) mcr<={wd[4],MODEM ? wd[3:0] : 4'b0};
            if (SHADOW && config_write && a==30 && !bad_config) lcr[6]<=wd[0];
            if (write_bank && !busy) lcr[7]<=wd[0];
            if (SHADOW && config_write && a==33 && !bad_config) mcr[4]<=wd[0];
            if (wr && a==7) scratch<=wd;
            if (AUTO_FLOW && config_write && a==14 && !bad_config) flow<=wd[1:0];
            if (config_write && a==15) tx_level<=!HAS_FIFO ? 0 : {1'b0,next_mark}>=capacity ? {AW{1'b1}} : next_mark[AW-1:0];
            if (config_write && a==41) halt<=HAS_FIFO && wd[0];
            if (blocked) busy_irq<=1;
            else if (rd && a==31) busy_irq<=0;
        end
    end

    (* async_reg="true" *) reg [4:0] meta, sync_in;
    (* async_reg="true" *) reg [4:0] pipe1,pipe2;
    wire [AW:0] threshold=(!multi || level==0) ? 1 :
                   (level==1) ? (DEPTH>>2) : (level==2) ? (DEPTH>>1) : DEPTH-{{(AW-1){1'b0}},2'b10};
    wire trigger=nr>=threshold;
    wire tx_low=multi ? nt<={1'b0,tx_level} : empty;
    wire permit=loop_en || !flow[0] || !sync_in[0];
    // Preserve characters in flight when a pause or break is requested.
    uart_lin_sync #(.FRACTIONAL(FRACTIONAL)) header(
        .clk,.resetn,.enabled(lin && !change_mode && !soft_reset),.tick,
        .pin(sync_in[4]),.tx_active(in_frame),.locked(lin_lock),.searching(lin_search),
        .break_event(lin_break),.error_event(lin_error),.update(lin_update),.rate(measured_rate));
    wire start_ok=!lin_search && !lin_update && permit && !dlab && !(multi && halt) && !flush_tx;
    uart_turnaround direction(
        .clk, .resetn, .enabled(rs && !soft_reset), .tick,
        .request((start_ok && !empty) || lcr[6]), .transmitting(in_frame),
        .lead_ticks,.tail_ticks,
        .rx_free(duplex || (!receiving && sync_in[4])), .drive(driving), .ready(rs_ready));
    wire tx_grant=start_ok && !lcr[6] && (!rs || rs_ready);
    wire [5:0] framing = nine ? 6'h0b : lcr[5:0];
    localparam integer TW = NINE ? 9 : 8;
    localparam integer RW = NINE ? 12 : 11;
    wire [TW-1:0] tx_front;
    wire [8:0] tx_word = 9'(tx_front);
    wire send_byte = put;
    wire [8:0] send_word = {marked,wd};
    wire consume, line;
    assign test_head = tx_word[7:0];
    uart_queue #(.AW(AW),.WIDTH(TW),.RX(0)) fifo_tx (
        .clk,.rst,.flush(flush_tx),.multi,.push(send_byte),.pop(consume || test_pop),
        .clear_oe(clear_tx_lost),.din(TW'(send_word)),.dout(tx_front),
        .count(nt),.overrun(tx_lost),.any_error());
    uart_emit serializer(
        .clk,.rst,.clear(soft_reset),.tick,.grant(tx_grant && !testing),
        .available(!empty),.format(framing),.data(tx_word[7:0]),.nine,
        .mark(tx_word[8]),.infrared(sir),.replace_head(send_byte && !multi),
        .consume,.level(line),
        .occupied(in_frame),.light(optical));
    assign ser_tx = line && !(lcr[6] && !in_frame && (!rs || rs_ready));
    assign uart_tx=sir ? (irctrl[0] ? 1'b0 : optical) : loop_en || ser_tx;
    uart_sir_rx demod(
        .clk,.resetn,.enabled(sir && !soft_reset && (irctrl[0] || !in_frame)),.tick,
        .pin(irctrl[0] ? !optical : irctrl[1] ? ir_qualified : sync_in[4]),.level(ir_rx));

    reg [1:0] samples;
    wire suppress=lin && (!lin_lock || lin_search || lin_update);
    wire sample=suppress ? 1'b1 : sir ? ir_rx : loop_en ? ser_tx : (driving && !duplex) || sync_in[4];
    wire filtered=VOTE ? ((&samples) || (sample && |samples)) : sample;
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin meta<=31; pipe1<=31; pipe2<=31; sync_in<=31; samples<=3; end
        else begin
            meta<={uart_rx,MODEM ? {dcd_n,ri_n,dsr_n} : 3'b111,
                   (MODEM || AUTO_FLOW) ? cts_n : 1'b1};
            pipe1<=meta;
            pipe2<=pipe1;
            sync_in<=SYNC_STAGES==2 ? meta : SYNC_STAGES==3 ? pipe1 : pipe2;
            if (soft_reset) samples<=3;
            else if (tick) samples<={samples[0],sample};
        end
    end
    wire rx_tick=tick && !dlab && !((config_write && a==3 && wd[7] || write_bank && wd[0]) && !busy);
    wire complete, marked_rx, addressed;
    wire [7:0] frame_ticks;
    uart_sample decoder(
        .clk,.rst,.clear(soft_reset || suppress || testing),.tick(rx_tick),
        .pin(filtered),.nine,.format(framing),.occupied(receiving),
        .valid(complete),.mark(marked_rx),.record(incoming),.duration(frame_ticks));
    uart_address_match destination(
        .value(incoming[10:3]),.primary_addr(own_addr),.mask,.second,
        .secondary(filter_ctl[0]),.broadcast(mode[5]),.hit(addressed));
    // Keep a damaged address distinct from payload until after filtering.
    wire address_valid = marked_rx && !incoming[0];
    reg listening;
    assign selected = listening;
    always @(posedge clk or negedge resetn)
        if (!resetn) listening<=0;
        else if (change_mode || flush_rx || !mode[4]) listening<=0;
        else if (complete && (marked_rx || incoming[0])) listening<=address_valid && addressed;
    wire accept_word = !mode[4] || (marked_rx ? address_valid && addressed && !filter_ctl[1] : listening);
    // A subsequent LIN header starts with a full-frame low before the
    // synchronizer recognizes the longer LIN break. Keep it out of RX.
    assign arrival = complete && accept_word && !suppress && !(lin && incoming[2]);
    wire [RW-1:0] rx_front;
    wire [11:0] deposit = test_push ? {1'b0,wd,3'b0} : {address_valid,incoming};
    assign {head_mark,head}=12'(rx_front);
    uart_queue #(.AW(AW),.WIDTH(RW),.RX(1)) fifo_rx (
        .clk,.rst,.flush(flush_rx),.multi,.push(arrival || test_push),.pop,
        .clear_oe(clear_lsr),.din(RW'(deposit)),.dout(rx_front),
        .count(nr),.overrun(overflow),.any_error(rx_error));

    // Four complete character times, including any fractional stop.
    always @(posedge clk or negedge resetn)
        if (!resetn) timeout_count<=0;
        else if (flush_rx || pop || arrival || !data_ready)
            timeout_count<={frame_ticks,2'b0}-1'b1;
        else if (rx_tick && timeout_count!=0) timeout_count<=timeout_count-1'b1;
    uart_lin_frame subscriber(
        .clk,.resetn,.enabled(lin && frame_cfg[3:0]!=0 && !soft_reset && !change_mode),
        .tick,.begin_frame(lin_update),.new_break(lin_break),.flush(flush_rx),
        .length(frame_cfg[3:0]),.classic(frame_cfg[4]),.arrived(arrival),.incoming,
        .lost(!pop && (multi ? nr==DEPTH : data_ready)),
        .clear_events(wr && a==55 ? wd[6:0] : 7'b0),.active(frame_active),
        .events(frame_events),.pid(frame_pid));
    assign {out2_n,out1_n,rts_n,dtr_n}=loop_en ? 4'hf :
            {~mcr[3:2],rs ? !driving : flow[1] ? trigger : ~mcr[1],~mcr[0]};
    wire [3:0] modem=!MODEM ? 4'b0 : loop_en ? {mcr[3:2],mcr[0],mcr[1]} : ~sync_in[3:0];
    reg [3:0] previous, changes;
    reg last_loop;
    wire [3:0] delta=(modem ^ previous) & {1'b1,previous[2],2'b11};
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin previous<=0; changes<=0; last_loop<=0; end
        else if (soft_reset) begin previous<=0; changes<=0; last_loop<=0; end
        else begin
            previous<=modem; last_loop<=loop_en;
            changes<=((rd && a==6) ? 4'b0 : changes) |
                     ((last_loop==loop_en) ? delta : 4'b0);
        end
    end

    reg seen, tx_mask, cti;
    wire [2:0] tags=data_ready ?
            {head[2],head[0],head[1]} : 3'b0;
    wire [2:0] errors=seen ? 3'b0 : tags;
    wire [7:0] lsr={rx_error,empty && !in_frame,empty,errors,overflow,data_ready};
    wire [3:0] cause=(ier[2] && |lsr[4:1]) ? 6 :
                     (ier[0] && trigger) ? 4 :
                     (ier[0] && cti) ? 12 :
                     (ier[1] && tx_low && !tx_mask) ? 2 :
                     (ier[3] && |changes) ? 0 : busy_irq ? 7 : 1;
    assign irq=!testing && cause!=1;
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin seen<=0; tx_mask<=0; cti<=0; end
        else if (soft_reset) begin seen<=0; tx_mask<=0; cti<=0; end
        else begin
            if (flush_rx || pop || !data_ready || (arrival && !multi)) seen<=0;
            else if (clear_lsr) seen<=1;
            if (put || !ier[1] || !tx_low || flush_tx || (wr && a==15)) tx_mask<=0;
            else if (rd && a==2 && cause==2) tx_mask<=1;
            if (flush_rx || pop || !data_ready || !multi) cti<=0;
            else if (timeout_count==0 && !arrival) cti<=1;
        end
    end
    wire sw_ack=wr && a==42 && wd[0];
    // Internal levels are active high. Legacy pin names are fixed across profiles.
    localparam RESET_REQUEST = DMA && DMA_RESET==2;
    reg tx_req,tx_single,rx_req,rx_single,configured;
    wire dma_armed=DMA && (DMA_RESET!=1 || configured);
    wire ack_tx=DMA_LOW ? !dma_tx_ack_n : dma_tx_ack_n;
    wire ack_rx=DMA_LOW ? !dma_rx_ack_n : dma_rx_ack_n;
    assign dma_tx_req_n=DMA_LOW ^ tx_req;
    assign dma_tx_single_n=DMA_LOW ^ tx_single;
    assign dma_rx_req_n=DMA_LOW ^ rx_req;
    assign dma_rx_single_n=DMA_LOW ^ rx_single;
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin
            configured<=0;
            tx_req<=RESET_REQUEST; tx_single<=RESET_REQUEST; rx_req<=0; rx_single<=0;
        end else if (soft_reset) begin
            configured<=0;
            tx_req<=RESET_REQUEST; tx_single<=RESET_REQUEST; rx_req<=0; rx_single<=0;
        end else if (DMA) begin
            if (!busy && ((config_write && a==3 && !wd[7]) || (write_bank && !wd[0]))) configured<=1;
            if (testing || enter_test || ack_tx || sw_ack || flush_tx || !dma_armed) begin
                tx_req<=0; tx_single<=0;
            end else begin
                if (tx_low) tx_req<=1;
                if (multi ? nt!=DEPTH : empty) tx_single<=1;
            end
            if (testing || enter_test || ack_rx || sw_ack || flush_rx) begin
                rx_req<=0; rx_single<=0;
            end else begin
                if (trigger) rx_req<=1;
                if (data_ready) rx_single<=1;
            end
        end
    end
    // Hints only. The integrator provides always-on wake detection and
    // glitch-free clock control. Neither signal drives an internal clock.
    reg [7:0] quiet_tx,quiet_rx;
    wire stop_hint=lin || driving || psel || !resetn || testing || dlab || lcr[6] || divisor==0;
    wire tx_quiet=!stop_hint && empty && !in_frame && !irq && !(DMA && ack_tx);
    wire rx_quiet=!stop_hint && !data_ready && !arrival && !receiving && filtered &&
                  sample && !irq && !(DMA && ack_rx);
    always @(posedge clk or negedge resetn) begin
        if (!resetn) begin quiet_tx<=0; quiet_rx<=0; end
        else begin
            if (!GATE || !tx_quiet) quiet_tx<=0;
            else if (tick && quiet_tx<192) quiet_tx<=quiet_tx+1'b1;
            if (!GATE || !rx_quiet) quiet_rx<=0;
            else if (tick && quiet_rx<192) quiet_rx<=quiet_rx+1'b1;
        end
    end
    assign tx_idle=GATE && tx_quiet && quiet_tx==192;
    assign rx_idle=GATE && rx_quiet && quiet_rx==192;

    reg [7:0] result;
    always @* begin
        case (a)
           0: result=dlab ? divisor[7:0] : data_ready ? head[10:3] : 0;
           1: result=dlab ? divisor[15:8] : {4'b0,ier};
           2: result={multi,multi,2'b0,cause};
           3: result=lcr;
           4: result={3'b0,mcr};
           5: result=lsr;
           6: result={modem,changes};
           7: result=scratch;
           8: result=dlab ? 0 : {lsr[7:5],tags,lsr[1:0]};
           9: result=captured;
          10: result={busy,multi,data_ready && (multi ? nr==DEPTH : 1'b1),
                      tx_lost,data_ready,lsr[6],empty,multi ? nt!=DEPTH : empty};
          11: result=8'(nt);
          12: result=8'(nr);
          13: result=fraction;
          14: result={6'b0,flow};
          15: result=8'(tx_level);
          17: result=8'h55;
          18: result=8'h12;
          19: result={1'b1,VOTE,DMA,2'b11,HAS_FIFO,AUTO_FLOW,FRACTIONAL};
          20: result=8'(DEPTH);
          21: result={4'b0,capacity[11:8]};
          22: result={4'b0,tx_high};
          23: result={4'b0,rx_high};
          24: result={5'b0,current_mark[10:8]};
          25: result={HAS_FIFO,2'(DMA_RESET),DMA && DMA_LOW,GATE,SHADOW,FIFO_TEST,MODEM};
          26: result={1'b0,3'(SYNC_STAGES),4'(APB_WIDTH/8)};
          27: result=SHADOW ? {level,5'b0,multi} : 0;
          28: result={7'b0,SHADOW && multi};
          29: result=SHADOW ? {6'b0,level} : 0;
          30: result={7'b0,SHADOW && lcr[6]};
          32: result={7'b0,SHADOW && dlab};
          33: result={7'b0,SHADOW && loop_en};
          34: result={7'b0,testing};
          36: result=testing && !empty ? test_head : 0;
          31: result={7'b0,busy};
          41: result={7'b0,multi && halt};
          43: result={4'b0,FEATURES};
          44: result={2'b0,mode};
          45: result={lin_lock,rejected,lin_search,lin_flags,selected,driving};
          46: result=own_addr;
          48: result={6'b0,nine && data_ready && head_mark,captured_mark};
          49: result=LIN ? divisor[7:0] : 0;
          50: result=LIN ? divisor[15:8] : 0;
          51: result=LIN ? fraction : 0;
          52: result=RS485 ? lead_ticks : 0;
          53: result=RS485 ? tail_ticks : 0;
          54: result=LIN ? {3'b0,frame_cfg} : 0;
          55: result=LIN ? {frame_active,frame_events} : 0;
          56: result=LIN ? frame_pid : 0;
          default: result=feature_data;
        endcase
    end
    assign prdata=rd ? APB_WIDTH'(result) : 0;
endmodule

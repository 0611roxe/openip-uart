`timescale 1ns/1ps
// Standalone waveform examples. Sample the public pins immediately before
// the rising edge. Both clock inputs run at 100 MHz with zero phase offset.
module manual_trace;
    `include "options.svh"
    reg clk=0, resetn=0, psel=0, penable=0, pwrite=0;
    reg [7:0] paddr=0;
    reg [31:0] pwdata=0;
    wire [31:0] prdata;
    wire irq, pready, pslverr, uart_tx, sleep_ack, wake_pending;
    wire dma_rx_req_n, dma_rx_single_n, rs485_de, rs485_re_n;
    reg uart_rx=1, sleep_req=0, wake_req=0, dma_rx_ack_n=1;
    reg [7:0] result;
    integer trace_id=0;
    uart_platform dut(
        .pclk(clk), .sclk(clk), .presetn(resetn), .sresetn(resetn),
        .psel, .penable, .pwrite, .paddr, .pwdata, .prdata, .pready, .pslverr,
        .pstrb({3'b0,pwrite}), .pprot(3'd1), .irq, .uart_rx, .uart_tx,
        .cts_n(1'b1), .dsr_n(1'b1), .ri_n(1'b1), .dcd_n(1'b1),
        .test_en(1'b0), .sleep_req, .wake_req, .sleep_ack, .wake_pending,
        .dma_tx_ack_n(1'b1), .dma_rx_ack_n, .dma_rx_req_n, .dma_rx_single_n,
        .rs485_de, .rs485_re_n
`ifdef UART_TEST_MBIST
        ,.mbist_mode(1'b0), .mbist_start(1'b0)
`endif
    );
    always #5 clk=!clk;
    initial #100000 $fatal(1,"manual trace timeout");
    always @(posedge clk) if (trace_id!=0)
        $display("PIN %0d %b",trace_id,
           {psel,penable,pwrite,pready,pslverr,uart_tx,dma_rx_req_n,dma_rx_single_n,
            dma_rx_ack_n,sleep_req,sleep_ack,wake_req,wake_pending,rs485_de,rs485_re_n,irq});

    task automatic cycles(input integer n);
        repeat(n) @(negedge clk);
    endtask
    task automatic access_reg(input bit wr, input [7:0] address,data, input bit fail);
        cycles(1);
        psel=1; penable=0; paddr=address; pwrite=wr; pwdata=data;
        cycles(1);
        penable=1;
        do @(posedge clk); while(pready===0);
        if (pready!==1 || pslverr!==fail || (fail && prdata!==0))
            $fatal(1,"unexpected APB response");
        result=prdata[7:0];
        cycles(1);
        psel=0; penable=0; pwrite=0;
    endtask
    task automatic put(input [7:0] addr,value);
        access_reg(1,addr,value,0);
    endtask
    task automatic setup;
        put('h40,'ha5); put('h0c,'h83); put(4,0); put(0,2);
        put('h34,0); put('h0c,3); put(8,7);
    endtask

    reg [9:0] frame={1'b1,8'ha6,1'b0};
    initial begin
        cycles(4); resetn=1; cycles(5);
        trace_id=1;
        access_reg(0,'h44,0,0);
        if (result!==8'h55) $fatal(1,"ID mismatch");
        cycles(1);
        trace_id=2;
        access_reg(0,'h45,0,1);
        cycles(1); trace_id=0;
        setup();
        trace_id=3; put(0,'ha6); cycles(420); trace_id=0;
        put(4,1);
        for(integer k=0;k<10;k++) begin uart_rx=frame[k]; cycles(32); end
        cycles(16);
        if (irq!==1 || dma_rx_req_n!==0 || dma_rx_single_n!==0) $fatal(1,"no DMA request");
        trace_id=4; access_reg(0,0,0,0);
        if (result!==8'ha6) $fatal(1,"RBR mismatch");
        cycles(1); dma_rx_ack_n=0; cycles(1); dma_rx_ack_n=1; cycles(2);
        if (irq!==0 || dma_rx_req_n!==1 || dma_rx_single_n!==1) $fatal(1,"DMA not cleared");
        trace_id=0; cycles(450);
        trace_id=5; cycles(1); sleep_req=1; cycles(3);
        if (sleep_ack!==1) $fatal(1,"sleep handshake");
        wake_req=1; cycles(1); wake_req=0; cycles(2);
        if (wake_pending!==1 || sleep_ack!==0) $fatal(1,"explicit wake");
        sleep_req=0; cycles(2); trace_id=0;
        if (wake_pending!==0) $fatal(1,"pending");
        if (EXTENSIONS & 1) begin
            setup(); put('he4,5); put('hb0,1);
            trace_id=6; put(0,'ha6); cycles(450); trace_id=0;
        end
        if (EXTENSIONS & 2) begin
            setup(); put('hb0,2);
            trace_id=7; put('hbc,'h26); cycles(450); trace_id=0;
        end
        if (EXTENSIONS & 4) begin
            setup(); put('hb0,4);
            trace_id=8; put(0,'ha6); cycles(420); trace_id=0;
        end
        $display("MANUAL_TRACE_PASS");
        $finish;
    end
endmodule

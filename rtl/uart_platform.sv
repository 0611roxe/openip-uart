`timescale 1ns/1ps
// One outstanding APB4 transfer. Only the low data byte is implemented.
// Either reset cancels both sides. The requester must cancel any access too.
module uart_platform (
    input wire pclk, presetn, sclk, sresetn,
    input wire psel, penable, pwrite,
    input wire [3:0] pstrb, input wire [2:0] pprot,
    input wire [7:0] paddr, input wire [31:0] pwdata,
    output wire [31:0] prdata, output wire pready, pslverr,
    input wire uart_rx, output wire uart_tx, irq, baud_tick, tx_idle, rx_idle,
    input wire cts_n, dsr_n, ri_n, dcd_n,
    output wire rts_n, dtr_n, out1_n, out2_n,
    input wire dma_tx_ack_n, dma_rx_ack_n,
    output wire dma_tx_req_n, dma_tx_single_n, dma_rx_req_n, dma_rx_single_n,
    input wire sleep_req, wake_req, test_en,
    output wire sleep_ack, wake_pending, rs485_de, rs485_re_n
);
    wire both_n=presetn && sresetn;
    (* async_reg="true" *) reg [1:0] prelease, srelease;
    always @(posedge pclk or negedge both_n)
        if(!both_n) prelease<=0;
        else prelease<={prelease[0],1'b1};
    always @(posedge sclk or negedge both_n)
        if(!both_n) srelease<=0;
        else srelease<={srelease[0],1'b1};
    wire pn=prelease[1], sn=srelease[1];
    reg request, acknowledge, outstanding, done;
    reg [23:0] command, local_command;
    reg [8:0] response, result;
    wire local_irq, ready, fault;
    wire [31:0] data;
    reg irq_level;
    (* async_reg="true" *) reg [1:0] req_sync, ack_sync, irq_sync;
    always @(posedge pclk or negedge pn)
        if(!pn) begin ack_sync<=0;irq_sync<=0;end
        else begin
            ack_sync<={ack_sync[0],acknowledge};
            irq_sync<={irq_sync[0],irq_level};
        end
    always @(posedge sclk or negedge sn)
        if(!sn) begin req_sync<=0;irq_level<=0;end
        else begin req_sync<={req_sync[0],request};irq_level<=local_irq;end

    wire access=psel && penable;
    assign pready=access && done;
    assign pslverr=pready && result[8];
    assign prdata=pready && !result[8] ? {24'b0,result[7:0]} : 0;
    assign irq=irq_sync[1];
    // Launch in access so a master holding an early request through
    // synchronized reset release cannot lose its setup phase.
    always @(posedge pclk or negedge pn)
        if(!pn) begin
            command<=0;request<=0;outstanding<=0;done<=0;result<=0;
        end else if(done) begin
            done<=0;
        end else if(outstanding) begin
            if(ack_sync[1]==request) begin
                result<=response;outstanding<=0;done<=1;
            end
        end else if(access) begin
            command<={pprot,pstrb,pwrite,paddr,pwdata[7:0]};
            request<=!request;outstanding<=1;
        end

    localparam [1:0] IDLE=0, SETUP=1, ACCESS=2;
    reg [1:0] phase;
    // The bridge stays on the ungated serial reference clock.
    always @(posedge sclk or negedge sn)
        if(!sn) begin
            acknowledge<=0;phase<=IDLE;local_command<=0;response<=0;
        end else case(phase)
            IDLE: if(req_sync[1]!=acknowledge) begin
                local_command<=command;phase<=SETUP;
            end
            SETUP: phase<=ACCESS;
            ACCESS: if(ready) begin
                response<={fault,data[7:0]};
                acknowledge<=req_sync[1];phase<=IDLE;
            end
            default: phase<=IDLE;
        endcase
    uart_selected serial(
        .clk(sclk),.resetn(sn),.psel(phase!=IDLE),.penable(phase==ACCESS),
        .pprot(local_command[23:21]),.pstrb(local_command[20:17]),
        .pwrite(local_command[16]),.paddr(local_command[15:8]),
        .pwdata({24'b0,local_command[7:0]}),.prdata(data),.pready(ready),
        .pslverr(fault),.irq(local_irq),.*);
endmodule

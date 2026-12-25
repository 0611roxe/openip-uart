`timescale 1ns/1ps
// A transparent-low enable latch models an integrated clock gate.
// Implementations can bind uart_clock_gate to a characterized cell.
module uart_clock_gate(input wire clk, enable, output wire gated_clk);
    reg held;
    always_latch if (!clk) held = enable;
    assign gated_clk = clk & held;
endmodule

// Always-on control for the selected profile. Only the inner clock stops.
module uart_selected (
    input wire clk, resetn, psel, penable, pwrite,
    input wire [3:0] pstrb, input wire [2:0] pprot,
    input wire [7:0] paddr, input wire [31:0] pwdata,
    output wire [31:0] prdata, output wire pready, pslverr,
    input wire uart_rx, output wire uart_tx, irq, baud_tick, tx_idle, rx_idle,
    input wire cts_n, dsr_n, ri_n, dcd_n,
    output wire rts_n, dtr_n, out1_n, out2_n,
    input wire dma_tx_ack_n, dma_rx_ack_n,
    output wire dma_tx_req_n, dma_tx_single_n, dma_rx_req_n, dma_rx_single_n,
    input wire sleep_req, wake_req, test_en,
    output reg sleep_ack, wake_pending,
    output wire rs485_de, rs485_re_n
);
    // Asynchronous pins enter separate always-on synchronizers. A modem
    // change is compared with its preceding synchronized sample.
    (* async_reg="true" *) reg [4:0] wake_meta, wake_sync;
    reg [3:0] previous;
    always @(posedge clk or negedge resetn)
        if (!resetn) begin wake_meta<=31;wake_sync<=31;previous<=15;end
        else begin
            wake_meta<={uart_rx,cts_n,dsr_n,ri_n,dcd_n};
            wake_sync<=wake_meta;
            previous<=wake_sync[3:0];
        end
    wire external_event=!wake_sync[4] || previous!=wake_sync[3:0];
    wire service=psel || !dma_tx_ack_n || !dma_rx_ack_n || test_en || wake_req;
    wire activity=service || external_event || irq || rs485_de;
    // Once awakened, stay running until the requester has observed the
    // event and dropped its request. A coincident cancel wins.
    always @(posedge clk or negedge resetn)
        if (!resetn) begin sleep_ack<=0;wake_pending<=0;end
        else if (!sleep_req) begin sleep_ack<=0;wake_pending<=0;end
        else if (sleep_ack && activity) begin sleep_ack<=0;wake_pending<=1;end
        else if (!wake_pending && !activity && tx_idle && rx_idle) sleep_ack<=1;

    wire run_clock=!sleep_ack || !sleep_req || activity || !resetn;
    wire core_clk,core_tick;
    if (1'b1) begin : gated
        uart_clock_gate gate_impl(.clk,.enable(run_clock),.gated_clk(core_clk));
    end else begin : continuous
        assign core_clk=clk;
    end
    // A suspended divider can retain a high tick. Never export it as a
    // continuous sequence of enables while sleep is acknowledged.
    assign baud_tick=core_tick && !sleep_ack;
    wire [31:0] data;
    assign prdata=data;
    uart_ip #(.APB_WIDTH(32),.AUTO_FLOW(1),.AW(7),.DMA(1),.DMA_LOW(1),.DMA_RESET(0),.FIFO_TEST(1),.FRACTIONAL(1),.GATE(1),.LIN(1),.MODEM(1),.NINE(1),.RS485(1),.SHADOW(1),.SIR(1),.SYNC_STAGES(2),.VOTE(1)) core(
        .clk(core_clk),.psel,.ref_clk(clk),.pprot,.pstrb,.rs485_de,.rs485_re_n,.prdata(data),.baud_tick(core_tick),
        .resetn,.penable,.pwrite,.paddr,.pwdata,.pready,.pslverr,
        .uart_rx,.uart_tx,.irq,.tx_idle,.rx_idle,.cts_n,.dsr_n,.ri_n,.dcd_n,
        .rts_n,.dtr_n,.out1_n,.out2_n,.dma_tx_ack_n,.dma_rx_ack_n,
        .dma_tx_req_n,.dma_tx_single_n,.dma_rx_req_n,.dma_rx_single_n);
endmodule

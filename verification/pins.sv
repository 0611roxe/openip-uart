// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
// The same pin-only checks run on RTL and netlists. Neither clocks nor
// sampled data depend on a signal below the top-level interface.
module pins;
    `include "options.svh"
    reg pclk=0,sclk=0,presetn=1,sresetn=1,psel=0,penable=0,pwrite=0;
    reg [7:0] paddr=0;
    reg [31:0] pwdata=0;
    reg [3:0] pstrb=0;
    wire [31:0] prdata;
    wire pready,pslverr,uart_tx;
    reg drive=0,rx=1;
`ifdef UART_TEST_MBIST
    reg mbist_mode=0,mbist_start=0;
    wire mbist_active,mbist_busy,mbist_done;
    wire [BANK_COUNT-1:0] mbist_failed;
`endif
    uart_platform dut(.pclk,.sclk,.presetn,.sresetn,.psel,.penable,.pwrite,
        .pprot(3'd1),.pstrb,.paddr,.pwdata,.prdata,.pready,.pslverr,
        .uart_rx(drive ? rx : uart_tx),.uart_tx,.cts_n(1'b0),.dsr_n(1'b1),.ri_n(1'b1),.dcd_n(1'b1),
        .dma_tx_ack_n(1'b1),.dma_rx_ack_n(1'b1),
`ifdef UART_TEST_MBIST
        .mbist_mode,.mbist_start,.mbist_active,.mbist_busy,.mbist_done,.mbist_failed,
`endif
        .test_en(1'b0),.sleep_req(1'b0),.wake_req(1'b0));
    always #5 sclk=!sclk;
    initial begin #1;forever #7 pclk=!pclk;end
    initial #1500000 $fatal(1,"pin timeout");

    task automatic bus(input bit wr,input integer addr,val,mask);
        integer wait_cycles;
        begin
            @(negedge pclk); psel=1;pwrite=wr;paddr=addr*4;pstrb=wr;pwdata=wr ? val : 0;
            @(negedge pclk); penable=1; wait_cycles=0;
            @(posedge pclk);
            while (pready===0) begin
                wait_cycles++;
                if (wait_cycles>48) $fatal(1,"APB timeout");
                @(posedge pclk);
            end
            if (pready!==1 || pslverr!==0 || (!wr && (prdata & mask)!==(val & mask)))
                $fatal(1,"APB word %d wr=%b read=%h expected=%h mask=%h",addr,wr,prdata,val,mask);
            $display("BUS %b %02h %08h %d",wr,paddr,prdata,wait_cycles);
            @(negedge pclk); psel=0;penable=0;
        end
    endtask
    task automatic w(input integer addr,val);
        bus(1,addr,val,0);
    endtask
    task automatic r(input integer addr,val);
        bus(0,addr,val,-1);
    endtask
    task automatic hold_line(input bit value, input integer cycles);
        begin rx=value;repeat(cycles) @(negedge sclk);end
    endtask
    integer fmt,mask,t;
    initial begin
        #2; presetn=0;sresetn=0;#36;presetn=1;sresetn=1;
        repeat(6) @(negedge pclk);
        r(18,18);w(7,165);r(7,165);
        w(3,131);w(0,1);w(1,0);w(3,3);w(2,7);
        for(integer n=0;n<8;n++) for(integer p=0;p<5;p++) begin
            fmt=n+(p ? 8+16*(p-1) : 0);
            mask=(1<<(5+(n&3)))-1;
            w(3,fmt);r(3,fmt);w(0,165);w(0,90);
            repeat(406) @(negedge sclk);
            r(12,2);r(5,97);r(0,165 & mask);r(0,90 & mask);r(12,0);
        end
        // Drive a parity fault, a short false start and a sustained break.
        drive=1;w(3,11);hold_line(0,160);hold_line(1,28);
        bus(0,5,5,31);r(0,0);w(3,3);
        hold_line(0,4);hold_line(1,180);r(12,0);
        hold_line(0,380);hold_line(1,32);r(12,1);bus(0,5,25,31);r(0,0);
        w(0,255);w(16,165);r(3,0);r(12,0);
        if (uart_tx!==1) $fatal(1,"idle");
`ifdef UART_TEST_MBIST
        @(negedge sclk);mbist_mode=1;sresetn=0;
        repeat(4) @(negedge sclk);sresetn=1;
        repeat(6) @(negedge sclk);mbist_start=1;
        @(negedge sclk);mbist_start=0;t=0;
        while (mbist_done===0 && t<5200) begin
            if ({mbist_active,mbist_busy}!==2'b11) $fatal(1,"March busy");
            @(negedge sclk);t++;
        end
        if (mbist_done!==1 || mbist_busy!==0 || mbist_failed!==0 || t!=5121) $fatal(1,"March %d",t);
        $display("MARCH %d %d",BANK_COUNT,t);
`endif
        $display("PINS_PASS depth=%0d formats=40",QUEUE_DEPTH);
        $finish;
    end
endmodule

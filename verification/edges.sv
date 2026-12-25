// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
// Queue handoff and protocol boundaries using only public pins.
module edges;
    `include "options.svh"
    reg pclk=0,sclk=0,presetn=1,sresetn=1,psel=0,penable=0,pwrite=0;
    reg [7:0] paddr=0;
    reg [31:0] pwdata=0;
    reg [3:0] pstrb=0;
    wire [31:0] prdata;
    wire pready,pslverr,uart_tx;
    reg drive=0,rx=1;
`ifdef UART_TEST_MBIST
    wire mbist_mode=0,mbist_start=0;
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
    initial #2000000 $fatal(1,"pin timeout");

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
    task automatic byte_in(input integer b,tag_bit,input bit fault);
        begin
            hold_line(0,64);
            for(integer i=0;i<8;i++) hold_line(b[i],64);
            if (tag_bit>=0) hold_line(tag_bit[0],64);
            hold_line(!fault,64);hold_line(1,96);
        end
    endtask

    task automatic restart;
        begin
            presetn=0;sresetn=0;repeat(5) @(negedge sclk);presetn=1;sresetn=1;
            repeat(6) @(negedge pclk);
        end
    endtask
    initial begin
        // At these two clock periods, lags 9 and 10 place the next write
        // exactly at capture. Earlier overwrites must still set TXLOST.
        if (LIMIT==0) for(integer lag=0;lag<=12;lag++) begin
            restart();
            w(3,131);w(0,16);w(1,0);w(3,3);w(2,6);
            w(0,165);repeat(lag) @(negedge sclk);w(0,90);
            repeat(16) @(negedge sclk);
            r(11,lag>=9);bus(0,10,lag<9 ? 16 : 0,16);
            repeat(3030) @(negedge sclk);
            r(0,lag<9 ? 90 : 165);
            repeat(2700) @(negedge sclk);
            r(12,lag>=9);r(0,lag<9 ? 0 : 90);
        end
        restart();
        drive=1;
        w(3,131);w(0,4);w(1,0);w(3,3);w(2,7);
        if ((EXTENSIONS & 2)!=0) begin
            // A damaged address terminates selection and cannot be payload.
            w(46,103);w(44,18);byte_in(103,1,0);r(12,1);r(0,103);r(45,2);
            byte_in(102,1,1);byte_in(91,0,0);
            r(45,0);r(12,0);r(5,96);w(44,0);
        end
        if ((EXTENSIONS & 8)!=0) begin
            // While already locked, the second break must not enter RX.
            w(44,8);
            repeat(2) begin
                hold_line(0,896);hold_line(1,96);
                byte_in(85,-1,0);byte_in(128,-1,0);
                r(12,1);r(5,97);r(0,128);r(12,0);
            end
        end
        $display("EDGES_PASS timeout=%0d extensions=%0d",LIMIT,EXTENSIONS);
        $finish;
    end
endmodule

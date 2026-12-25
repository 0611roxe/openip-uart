`timescale 1ps/1ps
module reset_check;
    `include "options.svh"
    reg pclk=0,sclk=0,presetn=0,sresetn=0;
    reg psel=0,penable=0,pwrite=0,sleep_req=0,wake_req=0,test_en=0;
    reg [7:0] paddr=28;
    reg [31:0] pwdata=0;
    wire [31:0] prdata;
    wire pready,pslverr,sleep_ack,irq,uart_tx;
    reg mbist_mode=0,mbist_start=0;
    uart_platform dut(.pclk,.sclk,.presetn,.sresetn,.psel,.penable,.pwrite,
        .pprot(3'b001),.pstrb({3'd0,pwrite}),.paddr,.pwdata,.prdata,.pready,.pslverr,
        .uart_rx(1'b1),.cts_n(1'b1),.dsr_n(1'b1),.ri_n(1'b1),.dcd_n(1'b1),
        .dma_tx_ack_n(1'b1),.dma_rx_ack_n(1'b1),.sleep_req,.sleep_ack,.test_en,
        .wake_req,.irq,.uart_tx
`ifdef UART_TEST_MBIST
        ,.mbist_mode,.mbist_start
`endif
    );
    integer ph,sh,offset,side,where,i,count=0,pulses=0;
    time start_high;
    wire g=dut.serial.core_clk;
    initial begin
        if (!$value$plusargs("P=%d",ph) || !$value$plusargs("S=%d",sh) ||
            !$value$plusargs("O=%d",offset)) $fatal(1,"ARGS");
        forever #(ph) pclk=!pclk;
    end
    initial begin #1; #(offset); forever #(sh) sclk=!sclk; end
    initial #200000000 $fatal(1,"RESET_TIMEOUT");
    always @(posedge g) begin
        if (sclk!==1 || ($time-offset-1)%(2*sh)!=sh) $fatal(1,"EXTRA_EDGE");
        start_high=$time;
        pulses=pulses+1;
    end
    always @(negedge g) if (pulses>0 && $time-start_high!=sh) $fatal(1,"RUNT");
    task automatic access(input bit wr,input [7:0] v);
        begin
            @(negedge pclk);psel=1;pwrite=wr;pwdata=v;
            @(negedge pclk);penable=1;
            do @(negedge pclk); while (!pready);
            if (pslverr!==0 || prdata!==(wr?0:v)) $fatal(1,"REPLAY");
            @(negedge pclk);psel=0;penable=0;pwrite=0;
        end
    endtask
    task automatic release_bus;
        begin
            presetn=1;sresetn=1;
            fork
                begin
                    @(posedge pclk);#1;if (dut.pn!==0) $fatal(1,"EARLY_P");
                    @(posedge pclk);#1;if (dut.pn!==1) $fatal(1,"LATE_P");
                end
                begin
                    @(posedge sclk);#1;if (dut.sn!==0) $fatal(1,"EARLY_S");
                    @(posedge sclk);#1;if (dut.sn!==1) $fatal(1,"LATE_S");
                end
            join
            repeat(3) @(negedge pclk);
            if (irq!==0 || pready!==0 || uart_tx!==1 || dut.phase!==0 ||
                dut.outstanding!==0 || dut.request!==0 || dut.acknowledge!==0)
                $fatal(1,"PHANTOM");
        end
    endtask
    task automatic cancel;
        begin
            if (side!=1) presetn=0;
            if (side!=0) sresetn=0;
            #3;
            if (dut.pn!==0 || dut.sn!==0 || irq!==0 || pready!==0 ||
                dut.serial.resetn!==0 || dut.phase!==0 || sleep_ack!==0) $fatal(1,"CANCEL");
            psel=0;penable=0;pwrite=0;sleep_req=0;mbist_mode=0;mbist_start=0;
            repeat(3) @(negedge sclk);
            // Never change reset at a simulated clock edge.
            #((where*73+17)%sh);
            if (($time%ph)==0 || (($time-offset-1)%sh)==0) #5;
            if (($time%ph)==0 || (($time-offset-1)%sh)==0) #7;
            release_bus();
            access(0,0);access(1,8'h31);access(0,8'h31);
            count=count+1;
        end
    endtask
    initial begin
        repeat(4) @(negedge sclk);
        #37;release_bus();
        for (side=0;side<3;side=side+1) begin
            for (where=0;where<6;where=where+1) begin
                @(negedge pclk);psel=1;pwrite=1;pwdata=8'hfe;
                @(negedge pclk);penable=1;
                case(where)
                    0: wait(dut.outstanding);
                    1: wait(dut.req_sync[0]!=dut.acknowledge);
                    2: wait(dut.phase==1);
                    3: wait(dut.phase==2);
                    4: wait(dut.acknowledge==dut.request && dut.outstanding && dut.phase==0 &&
                            dut.ack_sync[1]!=dut.request);
                    5: wait(pready);
                endcase
                #23;cancel();
            end
            for (where=6;where<=8;where=where+1) begin
                paddr=12;access(1,131);paddr=0;access(1,4);paddr=12;access(1,3);paddr=28;
                @(negedge sclk);sleep_req=1;wait(sleep_ack);
                repeat(3) @(negedge sclk);
                i=pulses;repeat(3) @(negedge sclk);
                if (pulses!=i) $fatal(1,"NOT_STOPPED");
                if (where==6) begin @(posedge sclk);#67;end
                if (where==7) #87;
                if (where==8) begin
                    wake_req=1;@(posedge g);#27;wake_req=0;
                end
                cancel();
            end
            // Pending synchronized IRQ must drop even if PCLK is slower.
            paddr=4;access(1,2);wait(irq);#29;paddr=28;cancel();
`ifdef UART_TEST_MBIST
            presetn=0;sresetn=0;mbist_mode=1;
            repeat(3) @(negedge sclk);#37;release_bus();
            wait(dut.mbist_active);@(negedge sclk);mbist_start=1;
            wait(dut.mbist_busy);repeat(8) @(posedge sclk);
            if (dut.serial.resetn!==0) $fatal(1,"TEST_RESET");
            #91;cancel();
`endif
        end
        $display("RESET_PASS %0d %0d %0d %0d %0d",ph,sh,offset,count,pulses);
        $finish;
    end
endmodule

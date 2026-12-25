`timescale 1ns/1ps
// Black-box APB4 checks. Equal periods and a fixed 2 ns phase offset make
// the difference between two access latencies the local serial wait count.
module policy;
    `include "options.svh"
    reg pclk=0,sclk=0,presetn=0,sresetn=0;
    reg psel=0,penable=0,pwrite=0;
    reg [2:0] pprot=1;
    reg [3:0] pstrb=0;
    reg [7:0] paddr=0;
    reg [31:0] pwdata=0;
    wire [31:0] prdata;
    wire pready,pslverr;
    uart_platform dut(.pclk,.sclk,.presetn,.sresetn,.psel,.penable,.pwrite,
        .pprot,.pstrb,.paddr,.pwdata,.prdata,.pready,.pslverr,
        .uart_rx(1'b1),.cts_n(1'b1),.dsr_n(1'b1),.ri_n(1'b1),.dcd_n(1'b1),
        .dma_tx_ack_n(1'b1),.dma_rx_ack_n(1'b1),
`ifdef UART_TEST_MBIST
        .mbist_mode(1'b0),.mbist_start(1'b0),
`endif
        .test_en(1'b0),.sleep_req(1'b0),.wake_req(1'b0));
    always #5 pclk=!pclk;
    initial begin #2; forever #5 sclk=!sclk; end
    initial #4000000 $fatal(1,"POLICY_TIMEOUT");

    integer latency=-1, count=0;
    task automatic quiet;
        if ({pready,pslverr,prdata}!==0) $fatal(1,"POLICY_EARLY");
    endtask
    task automatic beat(input bit wr,input integer addr,data,mask,origin,
                        input bit error,input integer expected,extra);
        integer stalls;
        // Keep PSEL asserted for the next setup, with no idle cycles.
        @(negedge pclk);
        psel=1;penable=0;pwrite=wr;paddr=addr;pwdata=32'hdeadbe00 | data;
        pstrb=mask;pprot=origin;
        @(posedge pclk);quiet();
        @(negedge pclk);penable=1;
        stalls=0;
        @(posedge pclk);
        while (pready===0) begin
            quiet();
            stalls++;
            if (stalls>LIMIT+32) $fatal(1,"POLICY_STUCK");
            @(posedge pclk);
        end
        if (latency<0) latency=stalls;
        if (latency<=0 || stalls!=latency+extra)
            $fatal(1,"POLICY_WAIT addr=%h base=%d got=%d extra=%d",addr,latency,stalls,extra);
        if (pready!==1 || pslverr!==error || (error && prdata!==0) ||
            (!wr && !error && prdata!==expected))
            $fatal(1,"POLICY_BEAT w=%b addr=%h strb=%h prot=%h error=%b val=%h want=%h",
                   wr,paddr,pstrb,pprot,pslverr,prdata,expected);
        count++;
    endtask
    task automatic cancel(input bit serial);
        @(negedge pclk);psel=1;penable=0;paddr=28;pwrite=1;pwdata=99;pstrb=1;pprot=1;
        @(negedge pclk);penable=1;
        repeat(2)begin @(posedge pclk);quiet();end
        #1;psel=0;penable=0;
        if (serial) sresetn=0; else presetn=0;
        repeat(3)begin @(posedge pclk);quiet();end
        @(negedge pclk);sresetn=1;presetn=1;
        repeat(10)begin @(posedge pclk);quiet();end
        beat(0,28,0,0,1,0,0,0);
    endtask
    reg [7:0] scratch=0;
    reg denied;
    initial begin
        repeat(6)@(negedge pclk);
        presetn=1;sresetn=1;
        repeat(6)@(negedge pclk);
        beat(0,248,0,0,1,0,CAP,0);
        beat(0,172,0,0,1,0,EXTENSIONS,0);
        beat(0,176,0,0,1,0,0,0);
        // A disabled optional control reads zero and rejects writes.
        for (integer k=0;k<5;k++) begin
            if (!(CAP & (k==0 ? 1 : k==1 ? 2 : 4))) begin
                beat(1,228+4*k,1,1,1,1,0,0);
                beat(0,228+4*k,0,0,1,0,0,0);
            end
        end
        beat(0,80,0,0,1,0,QUEUE_DEPTH%256,0);
        beat(0,84,0,0,1,0,QUEUE_DEPTH/256,0);
        for (integer a=0;a<8;a++) begin
            denied=PROT==2 ? a!=1 : PROT==1 && a!=1 && a!=3;
            for (integer s=0;s<16;s++) begin
                beat(1,28,a*16+s+1,s,a,denied,0,0);
                if (!denied && s[0]) scratch=a*16+s+1;
                beat(0,28,0,0,1,0,scratch,0);
                beat(0,28,0,s,a,denied || s!=0,scratch,0);
            end
        end
        for(integer i=1;i<4;i++)begin
            beat(1,28+i,19,1,1,1,0,0);
            beat(0,28+i,0,0,1,1,0,0);
        end
        beat(0,28,0,0,1,0,scratch,0);
        // Invalid access and RXTAKE must never wait on an empty receiver.
        beat(0,0,0,4,1,1,0,0);
        if (PROT!=0) beat(0,0,0,0,0,1,0,0);
        beat(0,0,0,0,1,LIMIT!=0,0,LIMIT);
        beat(0,32,0,0,1,0,96,0);
        beat(1,0,52,1,1,0,0,0);
        beat(1,0,18,14,1,0,0,0);
        beat(1,0,18,1,1,LIMIT!=0,0,LIMIT);
        beat(0,44,0,0,1,0,1,0);
        beat(0,40,0,0,1,0,LIMIT==0 ? 16 : 0,0);
        beat(1,12,131,1,1,0,0,0);
        beat(1,0,2,1,1,0,0,0);
        beat(0,0,0,0,1,0,2,0);
        cancel(1);cancel(0);
        @(negedge pclk);psel=0;penable=0;
        $display("POLICY_PASS depth=%0d protection=%0d timeout=%0d latency=%0d completed=%0d",QUEUE_DEPTH,PROT,LIMIT,latency,count);
        $finish;
    end
endmodule

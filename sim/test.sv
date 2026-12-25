`timescale 1ns/1ps
module apb_tb;
    `include "options.svh"
    reg clk=0,resetn=0,psel=0,penable=0,pwrite=0;
    reg [7:0] paddr=0;
    reg [W-1:0] pwdata=0;
    reg [W/8-1:0] pstrb=0;
    reg [2:0] pprot=1;
    wire [W-1:0] prdata;
    wire pready,pslverr,uart_tx,irq,baud_tick,tx_idle,rx_idle,rts_n,dtr_n,out1_n,out2_n;
    wire dma_tx_req_n,dma_tx_single_n,dma_rx_req_n,dma_rx_single_n;
    wire cts_n=1,dsr_n=1,ri_n=1,dcd_n=1,dma_tx_ack_n=ACK,dma_rx_ack_n=ACK;
    reg uart_rx=1,sleep_req=0,wake_req=0,test_en=0;
    wire rs485_de,rs485_re_n,sleep_ack,wake_pending;
    localparam integer DEPTH=128;
    reg pclk=0,presetn=0;
    integer half_period=7,commits=0,stalls_seen=0,edges=0;
    initial begin
        if(!$value$plusargs("half=%d",half_period))half_period=7;
        #2;forever #(half_period) pclk=!pclk;
    end
    uart_platform dut(.sclk(clk),.sresetn(resetn),.*);
    always #5 clk=!clk;
    always @(posedge dut.serial.core_clk) edges++;
    always @(posedge clk) if(dut.sn && dut.phase==2) begin
        if(dut.ready) commits++;else stalls_seen++;
    end
    initial #50000000 $fatal(1,"timeout");
    integer waited;
    reg [7:0] value;
    task automatic cycles(input integer n);
        repeat(n)@(negedge clk);
    endtask
    task automatic xfer(input bit write_op,input integer addr,v,mask,prot,input bit fail,input integer stalls);
        integer issued,initial_stalls;
        @(negedge pclk);issued=commits;initial_stalls=stalls_seen;
        psel=1;penable=0;pwrite=write_op;paddr=addr;pwdata=v;pstrb=mask;pprot=prot;
        @(posedge pclk);
        if({pready,pslverr}!==0)$fatal(1,"setup");
        @(negedge pclk);penable=1;waited=0;
        @(posedge pclk);
        while(pready===0)begin
            if(pslverr!==0 || prdata!==0 || waited>=100+2*LIMIT)$fatal(1,"wait");
            waited++;@(posedge pclk);
        end
        if(pready!==1 || pslverr!==fail || (fail && prdata!==0) ||
           (^prdata===1'bx) || prdata>255 || commits!=issued+1 ||
           stalls_seen!=initial_stalls+stalls)$fatal(1,"response %d %h %b",addr,prdata,pslverr);
        value=prdata;
        @(negedge pclk);psel=0;penable=0;pwrite=0;pstrb=0;pprot=1;
    endtask
    task automatic cancel(input bit serial_reset);
        @(negedge pclk);psel=1;paddr=0;
        @(negedge pclk);penable=1;
        wait(LIMIT==0 ? dut.phase==1 : (dut.phase==2 && !dut.ready));#2;
        if(serial_reset)resetn=0;else presetn=0;
        psel=0;penable=0;#2;
        if({pready,pslverr,irq,sleep_ack,wake_pending}!==0)$fatal(1,"cancel");
        cycles(4);resetn=1;presetn=1;
    endtask
    task automatic put(input integer a,v);
        xfer(1,4*a,v,-1,1,0,0);
    endtask
    task automatic check_reg(input integer a,v);
        xfer(0,4*a,0,0,1,0,0);
        if(value!==v[7:0])$fatal(1,"word %d got %h expected %h",a,value,v);
    endtask
    task automatic setup(input integer div);
        put(16,165);put(3,131);put(0,div);put(1,div>>8);put(3,3);put(2,7);
    endtask
    task automatic send(input integer data,n,input bit ninth);
        uart_rx=0;cycles(n);
        for(integer i=0;i<8+ninth;i++)begin uart_rx=data[i];cycles(n);end
        uart_rx=1;cycles(n);
    endtask
    task automatic infrared;
        reg [9:0] frame;
        setup(4);put(58,1);put(44,4);
        xfer(1,232,0,1,1,1,0);
        put(0,8'ha6);
        repeat(700)begin cycles(1);if(uart_tx!==0)$fatal(1,"optical leakage");end
        check_reg(12,1);check_reg(0,8'ha6);
        setup(4);put(58,6);put(44,4);
        uart_rx=0;cycles(1);uart_rx=1;cycles(730);check_reg(12,0);
        if(MANAGED)begin
            sleep_req=1;cycles(900);if(sleep_ack!==1)$fatal(1,"no sleep");
        end
        frame={1'b1,8'h52,1'b0};
        for(integer j=0;j<10;j++)begin
            uart_rx=frame[j];cycles(2);uart_rx=1;cycles(62);
        end
        if(MANAGED && wake_pending!==1)$fatal(1,"no IR wake");
        sleep_req=0;cycles(20);
        check_reg(12,1);check_reg(0,8'h52);
        // 100 MHz, 9600 baud rounded to divisor 651. 141 clocks per pulse.
        setup(651);put(58,30);put(44,4);
        frame={1'b1,8'h96,1'b0};
        for(integer j=0;j<10;j++)begin
            uart_rx=frame[j];cycles(141);uart_rx=1;cycles(10416-141);
        end
        check_reg(12,1);check_reg(0,8'h96);
        $display("IR_NARROW_LOOP_PASS");
    endtask
    task automatic address;
        setup(2);check_reg(59,255);
        put(46,8'h30);put(59,8'hf0);put(60,8'h65);put(61,3);put(44,8'h32);
        xfer(1,236,0,1,1,1,0);
        send('h144,32,1);send(1,32,1);check_reg(12,0);
        send('h13b,32,1);send(2,32,1);check_reg(12,1);check_reg(0,2);
        send('h165,32,1);send(3,32,1);check_reg(0,3);
        send('h166,32,1);send(4,32,1);check_reg(12,0);
        send('h1ff,32,1);send(5,32,1);check_reg(0,5);
        put(2,3);send(6,32,1);check_reg(12,0);
        put(44,0);put(61,1);put(44,8'h12);
        send('h165,32,1);check_reg(8,97);check_reg(9,101);check_reg(48,1);
        put(16,165);check_reg(59,255);check_reg(61,0);
        $display("ADDRESS_FILTER_PASS");
    endtask
    function automatic [7:0] pattern(input integer i,r);
        pattern=((i*73)^(i>>3)^(i>>8)^((r==1)?255:0))&255;
    endfunction
    task automatic storage;
        put(16,165);put(2,7);put(34,195);check_reg(34,1);
        for(integer r=0;r<2;r++) begin
            for(integer i=0;i<DEPTH;i++) begin
                put(35,pattern(i,r));put(0,pattern(i,1-r));
            end
            check_reg(11,DEPTH);check_reg(22,DEPTH>>8);
            check_reg(12,DEPTH);check_reg(23,DEPTH>>8);
            for(integer i=0;i<DEPTH;i++) begin
                xfer(0,36*4,0,0,1,0,0);
                if(value!==pattern(i,1-r))$fatal(1,"TX_STORAGE %d %d",i,r);
                xfer(0,0,0,0,1,0,0);
                if(value!==pattern(i,r))$fatal(1,"RX_STORAGE %d %d",i,r);
            end
            check_reg(11,0);check_reg(22,0);check_reg(12,0);check_reg(23,0);
        end
        put(34,0);check_reg(34,0);
        $display("STORAGE_PASS depth=%d rounds=2",DEPTH);
    endtask
    integer mark;
    initial begin
        cycles(6);resetn=1;presetn=1;
        check_reg(62,CAP);
        put(7,99);xfer(1,28,0,14,1,0,0);
        for(integer i=0;i<8;i++)xfer(0,28,0,0,i,PROT==2 ? i!=1 : PROT==1 && i!=1 && i!=3,0);
        xfer(1,29,5,1,1,1,0);xfer(0,28,0,8,1,1,0);check_reg(7,99);
        xfer(0,0,0,0,1,LIMIT!=0,LIMIT);
        cancel(1);check_reg(7,0);put(7,90);cancel(0);check_reg(7,0);
        // Continuous PSEL with successive setup and access pairs.
        for(integer k=0;k<2;k++) begin
            @(negedge pclk);psel=1;paddr=28;penable=0;pwrite=!k;pwdata=77;pstrb=!k;
            @(negedge pclk);penable=1;
            do @(posedge pclk); while(!pready);
            if(pslverr!==0 || (k && prdata!==77))$fatal(1,"adjacent");
        end
        @(negedge pclk);psel=0;penable=0;
        setup(2);put(1,1);
        sleep_req=1;cycles(700);mark=edges;cycles(20);
        if(sleep_ack!==1 || mark!=edges)$fatal(1,"gate");
        check_reg(7,0);if(wake_pending!==1)$fatal(1,"APB wake");
        sleep_req=0;cycles(4);
        send(66,32,0);repeat(8)@(negedge pclk);
        if(irq!==1)$fatal(1,"interrupt");
        check_reg(0,66);repeat(8)@(negedge pclk);
        if(irq!==0)$fatal(1,"clear");
        sleep_req=1;cycles(800);if(!sleep_ack)$fatal(1,"resleep");
        resetn=0;cycles(3);resetn=1;sleep_req=0;cycles(5);
        $display("BRIDGE_PASS half=%d",half_period);
        if (CAP & 1) begin
        setup(2);put(57,5);put(44,1);
        fork
            send('h3c,32,0);
            begin cycles(13);put(0,'ha7);end
            begin
                @(negedge uart_tx);cycles(17);
                for(integer i=0;i<8;i++)begin
                    cycles(32);
                    if(uart_tx!==((8'ha7>>i)&1) || {rs485_de,rs485_re_n}!==2'b10)$fatal(1,"duplex");
                end
                @(negedge rs485_de);
            end
        join
        check_reg(12,1);check_reg(0,60);
        $display("DUPLEX_PASS");
        end
        if (CAP & 2) infrared();
        if (CAP & 4) address();
        if($test$plusargs("store"))storage();
        $display("PLATFORM_PASS depth=%d",DEPTH);$finish;
    end
endmodule

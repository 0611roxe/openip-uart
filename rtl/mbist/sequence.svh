    localparam integer BANKS=DEPTH/256;
    reg mbist_mode=0,mbist_start=0;
    wire mbist_active,mbist_done,mbist_busy;
    wire [BANKS-1:0] mbist_failed;
    wire [8:0] mbist_row;
    wire [2:0] mbist_step;

    wire [10:0] leaf_command [0:BANKS-1];
    wire [31:0] leaf_data [0:BANKS-1];
    for(genvar i=0;i<BANKS/2;i++)begin: monitor_banks
        `define WATCH(I,P) assign leaf_command[I]={P.en,P.we,P.addr}; assign leaf_data[I]=P.din;
        `WATCH(i,dut.serial.core.tx_engine.fifo_tx.storage.bank.banks[i].ram.macro_cell)
        `WATCH(i+BANKS/2,dut.serial.core.rx_engine.fifo_rx.storage.bank.banks[i].ram.macro_cell)
        `undef WATCH
    end
    task automatic start_test;
        resetn=0;presetn=0;mbist_mode=1;mbist_start=0;
        cycles(4);resetn=1;presetn=1;
        cycles(6);
        if({mbist_active,mbist_busy,mbist_done}!==3'b100 || mbist_failed!==0)$fatal(1,"arming");
        mbist_start=1;cycles(1);mbist_start=0;
        if(mbist_busy!==1)$fatal(1,"start");
    endtask
    integer issued;
    task automatic op(input integer index,input bit wr,pattern);
        if(dut.march[13:12]!==3 || dut.march[8:0]!==index[8:0] || dut.march[11]!==wr ||
          (wr && dut.march[10]!==pattern) || mbist_done!==0 || mbist_busy!==1)
            $fatal(1,"command %0d %h",issued,dut.march);
        for(integer k=0;k<BANKS;k++)begin
            if(leaf_command[k]!=={1'b1,wr,index[8:0]} ||
               (wr && leaf_data[k]!=={32{pattern}}))$fatal(1,"bank %d operation %d",k,issued);
        end
        issued++;cycles(1);
        if(!wr && dut.march[9]!==pattern)$fatal(1,"expected bit");
    endtask
    task automatic march_test(input integer inject);
        start_test();
        issued=0;
        fork
            begin
                for(integer i=0;i<512;i++)op(i,1,0);
                for(integer m=0;m<4;m++)for(integer i=0;i<512;i++)begin
                    op(m<2?i:511-i,0,m[0]);
                    op(m<2?i:511-i,1,!m[0]);
                end
                for(integer i=0;i<512;i++)op(i,0,0);
                if(issued!=5120 || dut.march[12]!==0 || mbist_done!==0)$fatal(1,"drain");
                cycles(1);
            end
            begin
                // Stimulus is synchronous to the serial domain except for APB.
                mbist_mode=0;
                cycles(8);mbist_start=1;cycles(2);mbist_start=0;
                xfer(1,28,55,1,1,1,0);
            end
            begin
                if(inject==1)begin
                    cycles(513);
                    force dut.serial.core.tx_engine.fifo_tx.storage.bank.banks[0].ram.q=32'h80000000;
                    cycles(1);
                    release dut.serial.core.tx_engine.fifo_tx.storage.bank.banks[0].ram.q;
                    cycles(9);
                    force dut.serial.core.rx_engine.fifo_rx.storage.bank.banks[0].ram.q=32'h1;
                    cycles(1);
                    release dut.serial.core.rx_engine.fifo_rx.storage.bank.banks[0].ram.q;
                end
                if(inject==2)begin
                    cycles(5120);
                    force dut.serial.core.rx_engine.fifo_rx.storage.bank.banks[BANKS/2-1].ram.q=32'h40000000;
                    cycles(1);
                    release dut.serial.core.rx_engine.fifo_rx.storage.bank.banks[BANKS/2-1].ram.q;
                end
            end
        join
        if({mbist_active,mbist_done,mbist_busy}!==3'b110)$fatal(1,"completion");
        case(inject)
            0: if(mbist_failed!==0)$fatal(1,"unexpected error %h",mbist_failed);
            1: if(mbist_failed!==((1<<(BANKS/2))|1) || mbist_step!==1 || mbist_row!==0)$fatal(1,"first %h %d %d",mbist_failed,mbist_step,mbist_row);
            2: if(mbist_failed!==(1<<(BANKS-1)) || mbist_step!==5 || mbist_row!==511)$fatal(1,"last");
        endcase
        mbist_start=1;cycles(3);mbist_start=0;
        if({mbist_done,mbist_busy}!==2'b10 || dut.march[12]!==0)$fatal(1,"restart");
        $display("MBIST_PASS depth=%0d case=%0d ops=%0d mask=%h",DEPTH,inject,issued,mbist_failed);
    endtask
    task automatic exercise;
        start_test();cycles(101);presetn=0;#1;
        if({mbist_done,mbist_busy,mbist_active}!==0)$fatal(1,"abort");
        march_test(0);march_test(1);march_test(2);
        resetn=0;mbist_mode=0;cycles(4);resetn=1;cycles(6);
        mbist_mode=1;mbist_start=1;cycles(3);
        if({mbist_active,mbist_done,mbist_busy}!==0)$fatal(1,"late strap");
        mbist_mode=0;mbist_start=0;
        check_reg(7,0);put(7,91);check_reg(7,91);
        resetn=0;cycles(3);
    endtask

// SPDX-License-Identifier: Apache-2.0
`timescale 1ns/1ps
// Independent bit and timing oracle. The expected bits never come from RX.
module engines;
    reg clk=0,rst=1,clear=0,tick=1,grant=0,available=0;
    reg [5:0] fmt=3;
    reg [7:0] data;
    reg nine=0,tag_bit=0,drive=0,rx=1;
    wire consume,level,busy,light,valid,mark,occupied;
    wire [10:0] record;
    wire [7:0] duration;
    uart_emit sender(.clk,.rst,.clear,.tick,.grant,.available,.format(fmt),.data,
        .nine,.mark(tag_bit),.infrared(1'b1),.replace_head(1'b0),.consume,.level,.occupied(busy),.light);
    uart_sample receiver(.clk,.rst,.clear,.tick,.pin(drive ? rx : level),.nine,
        .format(fmt),.occupied,.valid,.mark,.record,.duration);
    always #5 clk=!clk;

    integer got=0,sent=0,frames=0,bits,span,k;
    reg [7:0] masked;
    reg expected,par;
    task automatic step;
        begin @(negedge clk); end
    endtask
    task automatic pair_test(input integer setting, input bit ninth, input integer x);
        begin
            fmt=setting; nine=ninth; data=x; tag_bit=x&1;
            bits=5+(setting&3);
            masked=x & ((1<<bits)-1);
            span=16*(bits+2+fmt[3]) + (fmt[2] ? (bits==5 ? 8 : 16) : 0);
            par=ninth ? tag_bit : (fmt[5] ? !fmt[4] : (^masked ^ !fmt[4]));
            grant=1; available=1; step();
            if (consume || !level || !busy || duration!==span) $fatal(1,"reserve");
            step();
            if (!consume || !level) $fatal(1,"commit");
            got=0;sent=1;
            for (integer t=0;t<2*span;t++) begin
                step();
                if (consume) begin sent++; available=0; end
                k=(t%span)/16;
                expected=k==0 ? 0 : k<=bits ? masked[k-1] : k==bits+1 && fmt[3] ? par : 1;
                if (level!==expected || light!==(!expected && (t%span)%16<3) || !busy)
                    $fatal(1,"wire fmt=%h x=%h t=%d",fmt,x,t);
                if (valid) begin
                    got++;
                    if ({mark,record}!=={ninth && tag_bit,masked,3'b000}) $fatal(1,"RX");
                end
            end
            step();
            if (got!=2 || sent!=2 || busy || !level || occupied || valid || consume)
                $fatal(1,"count fmt=%h sent=%d got=%d",fmt,sent,got);
            frames+=got;
        end
    endtask
    initial begin
        repeat(2) step(); rst=0;
        grant=1;available=1;data=0;step();grant=0;step();
        if (busy || consume || !level) $fatal(1,"cancel");
        grant=1;step();step();grant=0;available=0;step();
        if (level || !busy) $fatal(1,"committed");
        clear=1;step();clear=0;
        if (!level || light || busy || occupied) $fatal(1,"abort");
        for (integer a=0;a<8;a++)
            for (integer p=0;p<5;p++)
                for (integer v=0;v<256;v++) pair_test(a+(p ? 8+16*(p-1) : 0),0,v);
        for (integer v=0;v<256;v++) pair_test(11,1,v);
        fmt=3; nine=0; drive=1;rx=0;repeat(8) step();rx=1;step();
        if (occupied || valid) $fatal(1,"false start");
        rx=0;repeat(159) step();
        tick=0;rx=1;step();tick=1;step();
        if (!valid || record!==11'd1) $fatal(1,"short low");
        rx=0;repeat(160) step();
        if (!valid || record!==11'd5) $fatal(1,"break");
        repeat(320) begin step();if (valid) $fatal(1,"repeated break");end
        rx=1;step();
        if (occupied) $fatal(1,"release");
        $display("ENGINES_PASS frames=%0d",frames);
        $finish;
    end
endmodule

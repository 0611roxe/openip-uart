`timescale 1ns/1ps
// Destructive single-port March C- diagnostic at the memory interface.
module march;
    reg clk=0,en=1,we=0;
    reg [8:0] addr=0;
    reg [31:0] din=0;
    wire [31:0] dout;
    uart_sram512x32 mem(.*);
    always #5 clk=!clk;
    integer count=0;
    task automatic access(input integer index,input bit wr,pattern);
        addr=index;we=wr;din={32{pattern}};
        @(negedge clk);
        count++;
        if(!wr && dout!==din)$fatal(1,"MARCH_DETECT index=%d step=%d got=%h",index,count,dout);
    endtask
    initial begin
        for(integer i=0;i<512;i++) access(i,1,0);
        for(integer m=0;m<4;m++)
            for(integer i=0;i<512;i++)begin
                access(m<2?i:511-i,0,m[0]);
                access(m<2?i:511-i,1,!m[0]);
            end
        for(integer i=0;i<512;i++) access(i,0,0);
        if(count!=5120)$fatal(1,"operation count");
        $display("MARCH_PASS 512x32 steps=5120");
        $finish;
    end
endmodule

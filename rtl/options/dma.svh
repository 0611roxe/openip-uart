    // ACK, software ACK and FIFO flush dominate either request policy.
    reg dma_level;
    wire dma_locked=a==39 && (testing || !empty || busy || dlab || |wd[7:1]);
    wire dma_select=wr && a==39;
    always @(posedge clk or negedge resetn)
        if (!resetn) dma_level<=0;
        else if (soft_reset) dma_level<=0;
        else if (dma_select) dma_level<=wd[0];

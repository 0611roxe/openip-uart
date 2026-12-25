"""Software-visible semantics for multi-field registers. Positions come from the kit."""

TEXT = """
IER.MS|Enable modem change interrupts.|使能调制解调器输入变化中断。
IER.LINE|Enable receive line error interrupts.|使能接收线路错误中断。
IER.TX|Enable transmit low watermark interrupts.|使能发送低水位中断。
IER.RX|Enable receive trigger and timeout interrupts.|使能接收触发和接收超时中断。
IIR.FIFO|00 selects the single-character path. 11 indicates FIFO mode.|00 表示单字符模式，11 表示 FIFO 模式。
IIR.ID|Highest pending cause. A read returning ID = 0x2 acknowledges TX.|当前最高优先级中断编码。读到 0x2 时应答发送中断。
FCR.TRIG|Codes 00, 01, 10 and 11 select {levels} received characters, respectively.|编码 00、01、10、11 对应的接收门限依次为 {levels} 个字符。
FCR.TXRST|Write 1 to issue a transmit FIFO flush pulse.|写 1 产生发送队列清空脉冲。
FCR.RXRST|Write 1 to issue a receive FIFO flush pulse.|写 1 产生接收队列清空脉冲。
FCR.EN|1 enables both FIFOs. A change of mode flushes both queues.|1 启用收发 FIFO，0 选择单字符模式。切换模式时清空两个队列。
LCR.DLAB|1 selects the divisor bank. 0 restores the data window.|1 打开分频窗口，0 恢复数据窗口。
LCR.BC|1 requests continuous low after the current frame. Clear to release.|1 请求持续输出低电平，当前帧发送完成后生效。清零解除请求。
LCR.SP|With PEN set, 1 selects fixed parity and 0 selects normal parity.|PEN 为 1 时，置 1 选择固定校验位，清零选择常规奇偶校验。
LCR.EPS|0 selects odd parity or a fixed 1. 1 selects even parity or a fixed 0.|常规校验时，0 为奇校验，1 为偶校验。固定校验时，0 发送 1，1 发送 0。
LCR.PEN|1 enables parity generation and checking. 0 disables parity.|1 启用奇偶校验，0 关闭校验。关闭时忽略 EPS 和 SP。
LCR.STOP|0 selects one stop bit. 1 selects 1.5 bits for five data bits or two otherwise.|0 表示 1 个停止位。置 1 时，5 位字长用 1.5 个停止位，其余用 2 个。
LCR.DLS|00, 01, 10 and 11 select 5, 6, 7 and 8 data bits. Use LCR = 0x03 for 8N1.|00、01、10、11 依次选择 5、6、7、8 位数据。8N1 对应 LCR = 0x03。
MCR.LOOP|1 routes TX to RX internally and holds uart_tx high in normal UART mode.|普通串口模式下，1 将发送数据回送至接收通路，uart_tx 保持高电平。
MCR.OUT2|1 drives out2_n low. In loopback this bit supplies DCD.|1 将 out2_n 拉低。内部回环时映射到 DCD。
MCR.OUT1|1 drives out1_n low. In loopback this bit supplies RI.|1 将 out1_n 拉低。内部回环时映射到 RI。
MCR.RTS|1 asserts manual RTS. Automatic RTS overrides this bit. Loopback feeds CTS.|手动模式下，1 将 rts_n 拉低。自动 RTS 接管该引脚。回环时映射到 CTS。
MCR.DTR|1 drives dtr_n low. In loopback this bit supplies DSR.|1 将 dtr_n 拉低。内部回环时映射到 DSR。
LSR.RFE|In FIFO mode at least one queued character has a line error.|FIFO 模式下，队列中至少有一个字符存在线路错误。
LSR.TEMT|The transmit queue and serial pipeline are idle.|发送队列为空且串行发送通路空闲。
LSR.THRE|The transmit queue is empty. A frame may still be on the wire.|发送队列为空，线路上仍可能有正在发送的帧。
LSR.BI|Break detected for the head character.|队首字符检测到持续低电平。
LSR.FE|Stop bit error on the head character.|队首字符的停止位错误。
LSR.PE|Parity error on the head character.|队首字符的校验位错误。
LSR.OE|Receive overrun. Incoming data was lost.|接收溢出，有数据丢失。
LSR.DR|A received character is available.|接收队列中有可读字符。
MSR.DCD|Active carrier detect.|载波检测有效。
MSR.RI|Active ring indicator.|振铃指示有效。
MSR.DSR|Active data set ready.|数据设备就绪。
MSR.CTS|Clear to send is asserted.|允许发送信号有效。
MSR.DDCD|Carrier detect changed.|载波检测状态发生变化。
MSR.DRI|Ring indication changed from asserted to inactive.|振铃指示从有效变为无效。
MSR.DDSR|Data set ready changed.|数据设备就绪状态发生变化。
MSR.DCTS|Clear to send changed.|允许发送状态发生变化。
FLAGS.BUSY|A configuration write to LCR can be blocked. Poll before changing format.|LCR 配置写入可能受阻。修改帧格式前应轮询此位。
FLAGS.FIFO|FIFO mode is enabled.|已启用 FIFO 模式。
FLAGS.FULLRX|The receive path cannot accept another character.|接收通路无剩余空间。
FLAGS.TXLOST|A transmit write was lost. Write 1 to clear. A new loss takes priority.|发送写入丢失。写 1 清除，新丢失事件优先。
FLAGS.RX|At least one received character is available.|至少有一个可读字符。
FLAGS.IDLE|The transmit queue and serializer are idle.|发送队列和串行发送通路均空闲。
FLAGS.EMPTY|The transmit queue is empty.|发送队列为空。
FLAGS.ROOM|The transmit queue can accept a character.|发送队列有可用空间。
FLOW.ARTS|1 controls RTS automatically using the receive threshold.|1 按接收门限自动控制 RTS。
FLOW.ACTS|1 requires active CTS to start transmission.|1 要求 CTS 有效后才允许开始发送。
VERSION.MAJOR|Major revision of the register interface.|寄存器接口主版本号。
VERSION.MINOR|Minor revision of the register interface.|寄存器接口次版本号。
CAP.PEEK|FLAGS.BUSY supports polling without acknowledgement.|可通过 FLAGS.BUSY 查询忙状态且不应答中断。
CAP.VOTE|Three-sample receive voting.|接收通路支持三点多数表决。
CAP.DMA|DMA handshake signals.|支持 DMA 握手。
CAP.SNAP|RXTAKE and RXDATA support atomic receive snapshots.|支持 RXTAKE 与 RXDATA 接收快照。
CAP.RESET|Software reset using RESET.|支持通过 RESET 软复位。
CAP.MARK|Programmable transmit watermark.|支持可编程发送门限。
CAP.AUTO|Automatic modem flow control.|支持硬件自动流控。
CAP.FRAC|Fractional baud rate divider.|支持小数分频。
CAP2.FIFO|Transmit and receive FIFOs are present.|收发 FIFO 已实现。
CAP2.DMA_RESET|Reset policy for DMA requests. Code 0 is the default policy.|DMA 请求复位策略。编码 0 表示默认策略。
CAP2.DMA_LOW|1 indicates active-low DMA requests.|1 表示 DMA 请求低有效。
CAP2.GATE|The serial clock supports gating.|支持串行时钟门控。
CAP2.SHADOW|Independent access to selected control fields.|支持独立访问部分控制位。
CAP2.TEST|FIFO diagnostic mode is available.|支持 FIFO 诊断模式。
CAP2.MODEM|Modem control and status are implemented.|支持调制解调器控制与状态。
BUSCFG.STAGES|Number of synchronizer stages.|同步器级数。
BUSCFG.BYTES|Bus width in bytes. The register payload is one byte.|总线宽度，单位为字节。寄存器有效数据为一个字节。
SFCR.TRIG|Active RX trigger code. Encoding matches FCR.TRIG.|当前接收触发门限编码，与 FCR.TRIG 相同。
SFCR.EN|Current FIFO enable state.|当前 FIFO 使能状态。
XCAP.LIN|LIN monitoring is available.|支持 LIN 监听。
XCAP.SIR|Infrared pulses are available.|支持红外脉冲。
XCAP.NINE|Nine-bit addressing is available.|支持九位寻址。
XCAP.RS485|RS-485 direction control is available.|支持 RS-485 方向控制。
XMODE.BCAST|Enable broadcast matching with FILTER set.|在 FILTER 置位时使能广播匹配。
XMODE.FILTER|Enable address filtering in nine-bit mode.|在九位模式中启用地址过滤。
XMODE.LIN|Select LIN monitoring exclusively.|选择独占的 LIN 监听模式。
XMODE.SIR|Select infrared signaling exclusively.|选择独占的红外模式。
XMODE.NINE|Enable nine-bit address marks.|使能九位地址标记。
XMODE.RS485|Enable RS-485 direction control.|使能 RS-485 方向控制。
XSTAT.LOCK|LIN baud detection is locked.|LIN 测速已锁定。
XSTAT.REJECT|A configuration change was rejected.|配置变更被拒绝。
XSTAT.SEARCH|LIN synchronization search is active.|正在搜索 LIN 同步场。
XSTAT.ERROR|LIN synchronization error.|LIN 同步错误。
XSTAT.SYNC|A LIN synchronization update occurred.|LIN 同步更新事件。
XSTAT.BREAK|A LIN break was detected.|检测到 LIN 间隔场。
XSTAT.MATCH|The nine-bit address filter has selected this receiver.|九位地址过滤器已选中本接收端。
XSTAT.DRIVE|The RS-485 direction controller is driving the bus.|RS-485 方向控制器正在驱动总线。
RX9.HEAD|Mark of the current receive queue head.|当前接收队首的标记位。
RX9.TAKEN|Mark captured by the last RXTAKE read.|上一次读取 RXTAKE 捕获的标记位。
LINCFG.CLASSIC|1 selects classic checksum. Diagnostic identifiers always use classic checksum.|1 选择经典校验和。诊断标识符始终使用经典校验和。
LINCFG.LEN|0 disables monitoring. Values 1 through 8 select the payload length in bytes.|0 关闭帧监听，1 至 8 表示以字节为单位的有效载荷长度。
LINSTAT.ACTIVE|The receiver is monitoring a frame.|正在监听一帧。
LINSTAT.TIMEOUT|Frame reception timed out.|帧接收超时。
LINSTAT.LOST|Receive data was lost.|接收数据丢失。
LINSTAT.ABORT|Frame reception was interrupted.|帧接收中止。
LINSTAT.LINE|A line error occurred.|发生线路错误。
LINSTAT.SUMERR|Checksum mismatch.|校验和不匹配。
LINSTAT.PIDERR|Protected identifier parity mismatch.|受保护标识符校验错误。
LINSTAT.PASS|Frame verification succeeded.|帧校验通过。
IRCTRL.MINUS1|Minimum consecutive low sample count minus one.|连续低电平采样次数的下限减一。
IRCTRL.LP|Enable low pulse qualification on the external receiver.|启用外部接收通路的低脉冲过滤。
IRCTRL.LOOP|Select internal infrared loopback.|选择红外内部回环。
ACTRL.PAYLOAD|Suppress a matched address and queue the payload only.|不将匹配的地址入队，仅接收有效载荷。
ACTRL.SECOND|Enable the secondary exact address comparison.|启用第二地址精确匹配。
PCAP.PROTECT|0 accepts all, 1 requires privileged data, 2 requires secure privileged data.|0 允许全部访问，1 要求特权数据访问，2 要求安全特权数据访问。
PCAP.WAIT|Resource waits are enabled.|已启用资源等待。
PCAP.FILTER|Nine-bit address filtering is available.|支持九位地址过滤。
PCAP.IR|The infrared interface is present.|已实现红外接口。
PCAP.DIR|RS-485 direction pins are supported.|支持 RS-485 方向控制引脚。
OPTSTAT.ARMED|A transmit address prefix is pending.|发送地址前缀待处理。
OPTSTAT.FAST_WAKE|Fast wake sampling is implemented.|已实现快速唤醒采样。
OPTSTAT.AUTO_ADDRESS|Automatic address prefix insertion is available.|支持自动插入地址前缀。
OPTSTAT.DMA_MODES|DMA request mode is selectable.|支持选择 DMA 请求模式。
OPTSTAT.INDEPENDENT_RTS|The RTS threshold is independently programmable.|可独立设置 RTS 门限。
"""
FIELDS={key:(en,cn) for key,en,cn in (row.split('|') for row in TEXT.strip().splitlines())}


def explain(reg,fields,depth,zh):
    """Single-control registers are already explained by the register description."""
    if sum(name!='RSVD' for _,name,_ in fields)<2:
        return []
    levels=('、' if zh else ', ').join(map(str,(1,depth//4,depth//2,depth-2)))
    result=[]
    for bits,name,_ in fields:
        if name=='RSVD':
            message=('Reserved.','保留位。')[zh]
        else:
            key='LSR' if reg=='RXTAKE' else reg
            message=FIELDS[key+'.'+name][zh].format(levels=levels)
        result.append((bits,name,message))
    return result

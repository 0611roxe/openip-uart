"""Plan matching PDF, HTML and Markdown chapters for the selected instance."""
from xml.etree import ElementTree as ET
from . import reference


def ports(kit):
    xml,=(kit/'out/ipxact').glob('uart_platform_*.xml')
    result={}
    for p in ET.parse(xml).findall('.//{*}model/{*}ports/{*}port'):
        name=p.findtext('{*}name')
        direction=p.findtext('{*}wire/{*}direction')
        width=int(p.findtext('.//{*}vector/{*}left','0'))+1
        result[name]=(direction, width)
    return result


def plan(p,regs,zh,original,signals):
    def t(en,cn):
        return cn if zh else en
    def text(title,body):
        return ('text',title,body)
    def fig(key,en,cn):
        return ('figure',key,t(en,cn))
    def table(widths,head,rows,kind='table'):
        if sum(widths)!=500 or any(len(r)!=len(widths) for r in [head,*rows]):
            raise ValueError(head)
        return (kind,widths,head,rows)
    pages=[]
    def add(group,title,*blocks,sub='',branch=''):
        pages.append((group,title,sub,list(blocks),branch))
    def include(key,group,*extra):
        title,entries=base[key]
        add(group,title,*[text(*row) for row in entries],*extra)
    c=p['config']
    depth=c['depth']
    base={int(tag[:2]):(title,entries) for tag,title,entries in original}
    overview=t('Architecture','架构与接口')
    operation=t('Operation','配置与收发')
    modes=t('Serial modes','串行扩展')
    integration=t('Integration','驱动与集成')
    registers=t('Registers','寄存器')
    include(1,overview,fig('architecture','Data paths and clock domains. Control and data arrows show logical direction.',
                          '数据通路与时钟域。箭头表示控制与数据的逻辑方向。'))
    include(2,overview)
    seen=set()
    def pin_page(title,groups):
        rows=[]
        for names,domain,en,cn in groups:
            for name in names.split():
                direction,width=signals[name]
                if name in seen:
                    raise ValueError(name)
                seen.add(name)
                label=name if width==1 else f'{name}[{width-1}:0]'
                rows.append((label,t(direction.upper(),'输入' if direction=='in' else '输出'),domain,t(en,cn)))
        add(overview,title,table([122,43,66,269],t(('Port','I/O','Domain','Function'),('端口','方向','时钟域','功能与连接要求')),rows),
            branch=t('Pin reference','引脚参考'))
    pin_page(t('Bus, clocks and reset pins','总线、时钟与复位引脚'),[
        ('pclk','PCLK','Rising edge samples APB signals.','上升沿采样 APB 信号。'),
        ('sclk','SCLK','Serial reference. Keep running during sleep.','串行参考时钟。休眠时保持运行。'),
        ('presetn sresetn','Async','Low aborts both sides. Release synchronously in each domain.','任一路拉低均中止两侧操作。各域同步释放。'),
        ('psel','PCLK','Select the target in setup and access.','建立和访问阶段均选中目标。'),
        ('penable','PCLK','Low in setup, high during access and waits.','建立阶段为低，访问和等待期间为高。'),
        ('pwrite','PCLK','High for a write, low for a read.','高为写，低为读。'),
        ('paddr','PCLK','Byte offset from the aligned peripheral base.','相对于外设基地址的字节偏移。'),
        ('pstrb','PCLK','Byte enables. Select lane zero for writes.','写字节使能。写入时选通最低字节。'),
        ('pprot','PCLK','Access attributes. Value 1 works for every policy.','访问属性。值 1 适用于全部策略。'),
        ('pwdata','PCLK','Write payload in bits 7 to 0.','写数据位于低八位。'),
        ('prdata','PCLK','Zero outside a successful completion.','成功完成时读出数据，其余时间为零。'),
        ('pready','PCLK','High on the terminal access beat.','有效访问的最后一拍置高。'),
        ('pslverr','PCLK','Sample with PREADY. Discard failed reads.','随 PREADY 采样。丢弃失败的读数据。'),
        ('irq','PCLK','Active high, synchronized interrupt level.','高有效，已同步的中断电平。')])
    pin_page(t('Serial and modem pins','串行数据与调制解调器引脚'),[
        ('uart_rx','Async','Idle high. Connect a line receiver or tie high.','空闲为高。接线路接收器，未用时接高。'),
        ('uart_tx','SCLK','Ordinary UART idles high.','普通串行模式空闲为高。'),
        ('baud_tick','SCLK','Sample enable. Do not treat it as a clock.','采样使能。请勿当作独立时钟。'),
        ('tx_idle rx_idle','SCLK','Quiet indicators for power management.','供电源管理使用的静默指示。'),
        ('cts_n','Async','Clear to send. Automatic CTS checks active low.','低有效。自动 CTS 控制发送许可。'),
        ('dsr_n','Async','Data set ready. Tie high if unused.','数据设备就绪。未用时接高。'),
        ('ri_n','Async','Ring indicator. Tie high if unused.','振铃指示。未用时接高。'),
        ('dcd_n','Async','Carrier detect. Tie high if unused.','载波检测。未用时接高。'),
        ('rts_n','SCLK','Request to send or automatic receive flow.','请求发送或自动接收流控。'),
        ('dtr_n','SCLK','Data terminal ready, active low.','数据终端就绪，低有效。'),
        ('out1_n out2_n','SCLK','Auxiliary outputs, active low.','辅助输出，低有效。'),
        ('rs485_de','SCLK','External driver enable. Tied low when absent.','外部驱动使能。未配置时固定为低。'),
        ('rs485_re_n','SCLK','Receiver enable, active low. Tied low when absent.','接收使能，低有效。未配置时固定为低。')])
    pin_page(t('DMA and power control pins','DMA 与休眠握手引脚'),[
        ('dma_tx_req_n','SCLK','TX occupancy reached the low watermark.','发送占用量达到低水位条件。'),
        ('dma_tx_single_n','SCLK','Space for a transmit character.','发送队列有空位。'),
        ('dma_rx_req_n','SCLK','RX occupancy reached the receive trigger.','接收占用量达到触发门限。'),
        ('dma_rx_single_n','SCLK','At least one character is ready.','至少有一个字符可读。'),
        ('dma_tx_ack_n dma_rx_ack_n','SCLK','Drive low after servicing. Tie high if unused.','服务完成后拉低。未使用时接高。'),
        ('sleep_req','SCLK','Request internal clock gating. Tie low if unused.','请求内部时钟门控。未用时接低。'),
        ('sleep_ack','SCLK','The controller has accepted the sleep request.','控制器已接受休眠请求。'),
        ('wake_req','SCLK','Assert high to wake early. Tie low if unused.','主动拉高提前唤醒。未用时接低。'),
        ('wake_pending','SCLK','A wake occurred. Clear by dropping sleep_req.','发生唤醒。撤销 sleep_req 后清除。'),
        ('test_en','SCLK','Force the gate open. Hold low for normal use.','强制打开时钟门。正常运行保持为低。')])
    if p['mbist']!='none':
        pin_page(t('Memory test pins','存储器测试引脚'),[
            ('mbist_mode','SCLK','Strap at reset release. Keep low for UART use.','复位释放时采样。普通串口使用时保持为低。'),
            ('mbist_start','SCLK','Pulse to start a destructive test.','脉冲启动破坏性测试。'),
            ('mbist_active','SCLK','Test mode selected. The serial core is held in reset.','已选择测试模式。串行核保持复位。'),
            ('mbist_busy','SCLK','Test in progress.','测试正在进行。'),
            ('mbist_done','SCLK','Test completed. Inspect the failure bitmap.','测试完成。请读取失败位图。'),
            ('mbist_failed','SCLK','One failure bit per bank.','每一位标记一个存储块的失败状态。'),
            ('mbist_row mbist_step','SCLK','First failing row or test step.','首次失败的行号或测试步骤。')])
    if seen!=signals.keys():
        raise ValueError(f'Unlisted port {signals.keys()-seen}')
    add(overview,t('APB read and error response','APB 读访问与错误响应'),
        text(t('Reading the traces','读图方法'),t(
            'The bench drives PCLK and SCLK at 100 MHz with aligned edges. Each column records the value immediately before a rising edge. Index 1 is setup. Wait in access from 2 through 10. At 11, sample PREADY, PSLVERR and the read data together. Other clock ratios change the wait count.',
            '仿真中 PCLK 与 SCLK 均为 100 MHz，上升沿对齐。每列表示上升沿前的采样值。第 1 拍建立访问，第 2 至 10 拍等待，第 11 拍同时采样 PREADY、PSLVERR 和读数据。其他时钟比下等待拍数会变化。')),
        fig('read','Aligned read. ID at 0x44 returns 0x55 with PPROT = 1 and PSTRB = 0.',
            '对齐读取。PPROT = 1、PSTRB = 0 时读取 0x44 的 ID，结果为 0x55。'),
        fig('fault','Misaligned read at 0x45 with the same attributes. PSLVERR is high at completion. Discard the read data.',
            '访问属性不变，字节偏移改为未对齐的 0x45。完成拍 PSLVERR 为高，读数据无效。'))
    def transactions(rows):
        head=t(('Step','Operation','Register','Byte offset','Value or test','Function'),
               ('序号','操作','寄存器','字节偏移','数据或条件','功能说明'))
        index={r[0]:r for r in regs}
        actions={'R':t('Read','读'),'W':t('Write','写'),'P':t('Poll','轮询')}
        result=[]
        for i,(mode,key,value,en,cn) in enumerate(rows,1):
            _,word,access,*_=index[key]
            if ('R' if mode=='P' else mode) not in access:
                raise ValueError(key)
            result.append((str(i),actions[mode],key,f'0x{word*4:02X}',value,t(en,cn)))
        return table([34,60,55,67,85,199],head,result,kind='sequence')

    add(operation,t('UART initialization sequence','串口初始化与配置时序'),
        text(t('Initial conditions','初始条件'),t(
            'Release both resets with both clocks running. Use SCLK = 100 MHz, 115200 baud and 8N1. Keep the line idle and DMA inactive. Only the configuration routine may access the UART.',
            '两路时钟稳定运行后释放复位。本例采用 100 MHz 串行时钟，目标波特率为 115200，帧格式为 8N1。配置期间，线路应保持空闲，DMA 应暂停，仅允许初始化程序访问串口。')),
        text(t('APB4 transfer requirements','APB4 访问要求'),t(
            'Use PPROT = 1. Set PSTRB to 0 for reads and 1 for writes. Sample PSLVERR with PSEL, PENABLE and PREADY high. Stop on a bus error, polling timeout or readback mismatch.',
            'PPROT 固定为 1。读访问须将 PSTRB 设为 0，写访问设为 1。PSEL、PENABLE 和 PREADY 同时为高时采样 PSLVERR。总线报错、轮询超时或回读不符时，应终止配置。')),
        transactions([
            ('R','ID','0x55','Verify the device identifier.','核对器件标识。'),
            ('P','FLAGS','BUSY = 0','Wait for idle with a finite timeout.','在超时前确认串口空闲。'),
            ('W','IER','0x00','Mask interrupt sources with DLAB clear.','在 DLAB 为 0 时屏蔽常规中断。'),
            ('W','LCR','0x83','Select 8N1 and open the divisor bank.','选择 8N1，打开分频窗口。'),
            ('R','LCR','0x83','Confirm DLAB before divisor writes.','确认分频窗口已打开。'),
            ('W','DLM','0x00','Load the high byte of the divisor.','写入整数分频值高字节。'),
            ('W','DLL','0x36','Load the low byte. The divisor is 54.','写入低字节，整数分频值为 54。'),
            ('W','FRAC','0x41','Set the fraction to 65/256.','设置小数分频值为 65/256。'),
            ('R','DLM','0x00','Verify the upper byte.','校验整数分频值高字节。'),
            ('R','DLL','0x36','Verify the lower byte.','校验整数分频值低字节。'),
            ('R','FRAC','0x41','Verify the fraction.','校验小数分频值。'),
            ('W','FCR','0x07','Enable and flush both FIFOs.','启用并清空收发 FIFO。'),
            ('R','SFCR','0x01','Verify FIFO enable and trigger code.','核对 FIFO 使能位和触发门限编码。'),
            ('W','LCR','0x03','Clear DLAB to restore data access.','清除 DLAB，恢复数据窗口。'),
            ('R','LCR','0x03','Verify the data window and format.','校验数据窗口和帧格式。')]),
        text(t('Completion criteria','配置完成判据'),t(
            'Confirm LCR = 0x03 and SFCR = 0x01. A busy write can leave DLAB unchanged. Read SFCR to check FIFO settings because offset 0x08 reads IIR.',
            '全部访问成功并且回读值符合表 2-1 时，配置完成。忙时写入可能使 DLAB 保持原值，须核对 LCR。偏移 0x08 的读操作访问 IIR，队列配置应通过 SFCR 核对。')))
    add(operation,t('First transfer and reconfiguration','首次传输与重新配置'),
        text(t('Instance identification','实例识别'),t(
            'Before enabling data transfer, compare CAP, PCAP, XCAP, FIFO depth and option bits with the generated header. An absent OPTSTAT at 0xFC reads zero. CAP.PEEK indicates that FLAGS.BUSY is available without acknowledging interrupts.',
            '启动传输前，按实例头文件核对 CAP、PCAP、XCAP、FIFO 深度和可选功能位。若未实现 OPTSTAT，偏移 0xFC 读回零。CAP.PEEK 表示可通过 FLAGS.BUSY 查询忙状态且不应答中断。')),
        text(t('External loopback test','外部回环测试'),t(
            'In the testbench, connect uart_tx to uart_rx before transmission. Use the initialized 8N1 configuration and bounded polls. The receiver must return one character with no line errors.',
            '在仿真环境中，发送前将 uart_tx 连接至 uart_rx。采用上一节的 8N1 配置，对所有轮询设置超时上限。预期收到一个无线路错误的字符。下表偏移量以字节为单位。')),
        transactions([
            ('P','FLAGS','ROOM = 1','Wait for transmit capacity.','等待发送队列有可用空间。'),
            ('W','THR','0x55','Enqueue one character.','将一个字符写入发送队列。'),
            ('P','FLAGS','RX = 1','Wait for received data.','等待接收队列非空。'),
            ('R','RXTAKE','[4:0] = 0x01','Capture the head and verify its status.','锁存队首字符并检查接收状态。'),
            ('R','RXDATA','0x55','Compare the captured byte.','核对锁存的数据。'),
            ('P','FLAGS','IDLE = 1','Wait for the transmitter to finish.','等待发送通路空闲。')]),
        text(t('Data integrity','数据一致性'),t(
            'THR completion indicates that the bus transaction finished. Check FLAGS.TXLOST for dropped writes. RXTAKE consumes a character when DR is set. Prevent other readers from replacing the snapshot before reading RXDATA.',
            'THR 写入完成表示总线事务结束。通过 FLAGS.TXLOST 检查写入丢失。DR 置位时，读 RXTAKE 将取走一个字符。读取 RXDATA 前，应防止其他访问者覆盖快照。')),
        text(t('Reconfiguration conditions','重新配置条件'),t(
            'Stop DMA and competing writers, drain both queues, clear break and exit FIFO test. Confirm that TX and RX are idle. Changing FIFO mode flushes both queues. RESET = 0xA5 discards state and is reserved for recovery.',
            '暂停 DMA 和其他写入者，排空收发队列，解除持续低电平并退出 FIFO 测试。确认收发通路均空闲。切换 FIFO 模式会清空双向队列。写 RESET = 0xA5 将丢弃当前状态，仅用于故障恢复。')))
    add(operation,t('Serial frame and baud calculation','串行帧与波特率计算'),
        fig('serial','TX of 0xA6 in 8N1. With divisor 2 and FRAC = 0, each bit spans 32 SCLK cycles (320 ns at 100 MHz).',
            '以 8N1 发送 0xA6。整数分频值为 2、FRAC 为零，每位占 32 个 SCLK 周期，在 100 MHz 下为 320 ns。'),
        text(t('Wire order','线上位序'),t(
            'A low start bit follows idle high. Read D0 first. Here the data is 0, 1, 1, 0, 0, 1, 0, 1. A high stop bit ends the frame. Adjacent equal bits have no transition. The ordinary receiver uses a majority vote across three samples.',
            '线路空闲为高，起始位拉低。最低位 D0 先发，图中数据依次为 0、1、1、0、0、1、0、1。最后发送高电平停止位。相邻相同位之间不会产生跳变。普通接收通路对三个采样点进行多数表决。')),
        text(t('Selecting the nearest rate','计算最接近的分频值'),t(
            'Baud = SCLK / (16 x (D + FRAC / 256)). D = 0 stops the generator. Round 16 x SCLK_Hz / target_baud to obtain Q. Use D = Q >> 8 and FRAC = Q & 255. D must be 1 through 65535. Each fractional carry adds one SCLK cycle to a sample interval. An 8N1 frame occupies ten bit times.',
            '波特率 = SCLK / (16 x (D + FRAC / 256))。D 为零时停止分频。计算 Q = 16 x SCLK_Hz / 目标波特率并取最近整数。D = Q >> 8，FRAC = Q & 255。D 的范围为 1 至 65535。小数累加进位会使一次采样间隔增加一个 SCLK 周期。8N1 每帧占十个位时间。')),
        table([106,86,70,119,119],t(('Target','D','FRAC','Actual baud','Error (ppm)'),('目标波特率','整数 D','FRAC','实际波特率','偏差 (ppm)')),
              rates()),
        text(t('Example conditions','算例条件'),t(
            'All rows assume a 100 MHz serial reference. Check the combined errors of the local divider, reference clock and remote transmitter.',
            '表格均按 100 MHz 串行参考时钟计算。实际使用时请合并评估本地分频误差、参考时钟偏差和对端发送误差。')))
    include(4,operation)
    add(operation,t('Interrupt service and error recovery','中断服务与错误恢复'),
        table([69,90,111,230],t(('IIR[3:0]','Enable','Cause','Service action in priority order'),('中断码','使能位','原因','按优先级处理')),[
            ('0x6','IER[2]',t('Line status','线路状态'),t('Inspect LSR. Preserve per-byte tags using RXTAKE.','读取 LSR。使用 RXTAKE 保留逐字节错误标志。')),
            ('0x4','IER[0]',t('RX trigger','接收触发'),t('Drain below the selected trigger.','取出数据使水位低于门限。')),
            ('0xC','IER[0]',t('RX timeout','接收超时'),t('Read pending characters even below the trigger.','即使低于门限也应取走剩余字符。')),
            ('0x2','IER[1]',t('TX low','发送低水位'),t('The IIR read acknowledges it. Refill or mask.','读取 IIR 会应答。补充数据或关闭使能。')),
            ('0x0','IER[3]',t('Modem event','输入变化'),t('Read MSR and retain the change bits.','读取 MSR 并保存变化标志。')),
            ('0x7','-',t('Busy write','忙时写入'),t('Read USR. Retry configuration after idle.','读 USR 应答，空闲后重试配置。')),
            ('0x1','-',t('No interrupt','无中断'),t('Exit the service loop.','退出服务循环。'))]),
        text(t('Status belongs to a character','字符与错误状态配对'),t(
            'RXTAKE consumes the head when DR is set and copies its byte into RXDATA. Interpret BI, FE and PE on that item. OE indicates lost input. Reject or flag damaged data before passing it upstream. A second RXTAKE replaces the snapshot.',
            '若 DR 置位，读取 RXTAKE 会取走队首字符并把字节存入 RXDATA。BI、FE、PE 分别表示间隔、帧和校验错误。OE 提示输入数据丢失。向上层交付前应丢弃或标记错误字符。再次读取 RXTAKE 会覆盖快照。')),
        text(t('Busy writes and destructive reads','忙时写入与读副作用'),t(
            'A busy LCR write preserves format and DLAB but can still change the break bit. The busy interrupt is separate from PSLVERR. Use FLAGS.BUSY for polling. Read USR only when acknowledging the event. Bound the service loop if traffic continues.',
            '忙时写 LCR 会保留帧格式与 DLAB，但仍可能改变持续低电平位。忙中断与 PSLVERR 分开报告。轮询应读 FLAGS.BUSY，需要应答事件时才读 USR。持续收发时应限制单次服务循环长度。')))
    add(operation,t('Receive DMA handshake','接收 DMA 握手'),
        fig('dma','One pending RX byte. The RBR read completes at sample 11. The DMA master acknowledges at 13.',
            '接收队列中有一个字节。第 11 拍完成 RBR 读取，DMA 主机在第 13 拍应答。'),
        text(t('What the lines mean','信号含义'),t(
            'The default held mode asserts active-low RX request at the FIFO trigger and RX single when data is available. Here the trigger is one and IER.RX is enabled. IRQ follows the synchronized source. Both DMA lines remain asserted after the data read until the explicit acknowledgement.',
            '默认保持模式下，达到门限时接收请求拉低，有可读数据时单字节请求拉低。图中门限为 1，已使能 IER.RX。IRQ 反映同步后的中断源。读出数据后，两路 DMA 请求保持有效，直到收到显式应答。')),
        text(t('Size each transfer','限制每次传输长度'),t(
            'Service one byte per APB transfer. A held request can outlive its original condition. Check the available count before a burst and assign one consumer per queue. Acknowledge only after successful data movement. DMASA bit 0 clears both directions.',
            '每次 APB 访问传输一个字节。保持型请求可能在触发条件消失后仍有效。开始批量传输前核对可用数量，每个队列只分配一个消费者。数据传输成功后再应答。向 DMASA 位 0 写一会同时应答两个方向。')),
        text(t('Transmit path','发送通路'),t(
            'TX request indicates the low watermark. TX single indicates a free slot. Both can assert soon after reset. Mask an unused DMA channel and hold its acknowledgement high.',
            '发送请求表示达到低水位，单字节请求表示还有空位。两者在复位后即可有效。未用的 DMA 通道应屏蔽并将应答保持为高。')))
    add(operation,t('Sleep entry and explicit wake','休眠进入与主动唤醒'),
        fig('wake','SCLK samples. A one-cycle wake_req pulse at sample 4 wakes the gated domain.',
            '按 SCLK 采样。第 4 拍持续一个周期的 wake_req 脉冲唤醒门控时钟域。'),
        text(t('Before requesting sleep','请求前'),t(
            'Start the divider, close DLAB, stop DMA traffic and clear pending service. The example waits for quiet before raising sleep_req. With no activity, the two idle counters each require 192 sample enables. FLAGS.IDLE alone only describes the transmit path.',
            '启动分频器，关闭 DLAB，停止 DMA 传输并处理待服务事件。示例在静默后拉高 sleep_req。无活动时，两个空闲计数器各需累计 192 次采样使能。FLAGS.IDLE 只反映发送通路。')),
        text(t('At wake','唤醒时'),t(
            'Keep SCLK running. A local APB selection, test enable, DMA acknowledgement, synchronized RX low or modem change can restore the core clock. The example drives wake_req before any start bit. Observe sleep_ack low and wake_pending high, then drop sleep_req to clear pending.',
            '保持 SCLK 运行。本地 APB 选中、测试使能、DMA 应答、同步后的 RX 低电平或调制解调器输入变化都能恢复内核时钟。示例在起始位之前主动唤醒。确认 sleep_ack 为低且 wake_pending 为高后，撤销 sleep_req 清除待处理状态。')),
        text(t('Reset during an access','访问期间复位'),t(
            'Either reset cancels the bridge. Drop PSEL and PENABLE, restore both clocks and reinitialize. Check the peer before replaying any byte that may already have left the pin.',
            '任一路复位均会中止桥接。撤销 PSEL 和 PENABLE，恢复双时钟并重新初始化。对可能已经从引脚发出的字节，先核对对端状态再决定是否重发。')))
    if 5 in base:
        include(5,modes)
    if c['rs485']:
        add(modes,t('RS-485 driver timing','RS-485 收发器方向时序'),
            fig('direction','XDIR = 5, XMODE = 1. TX sends 0xA6 with 16 sample ticks programmed at each end.',
                'XDIR = 5、XMODE = 1。发送 0xA6，前后保护间隔均配置为 16 个采样节拍。'),
            text(t('Automatic direction','自动方向控制'),t(
                'With the divider set to 2, one sample tick spans two SCLK cycles. DE rises 38 SCLK cycles before the first start bit in this capture and stays high 32 cycles beyond the stop bit. The launch includes internal pipeline time. The programmed lead count alone does not predict the pin delay.',
                '整数分频为 2 时，每个采样节拍占两个 SCLK 周期。本次采样中 DE 在起始位前 38 个 SCLK 周期拉高，在停止位结束后继续保持 32 个周期。发送启动还包含内部流水时间，不能仅按提前计数推算引脚延迟。')),
            table([80,160,260],t(('XDIR','DE / RE_n','Application'),('XDIR','DE / RE_n','使用说明')),[
                ('0 - 3','bit 0 / bit 1',t('Manual drive. Select inactive pins before exit.','手动控制。退出前选择安全电平。')),
                ('4','!rts_n / !rts_n',t('Track RTS for a shared line.','共享线路时跟随 RTS。')),
                ('5','drive / 0',t('Automatic drive, receiver stays enabled.','自动驱动，接收器保持使能。'))]),
            text(t('Before releasing the bus','释放总线前'),t(
                'Wait for XSTAT.DRIVE to clear in automatic mode. Check the external driver turn-off time. Return XMODE to zero and restore XDIR to zero before ordinary UART operation.',
                '自动模式下等待 XSTAT.DRIVE 清零。另行核对外部驱动器关闭延迟。恢复普通 UART 前将 XMODE 和 XDIR 均清零。')))
    if c['nine']:
        add(modes,t('Address marks and filtering','地址标记与过滤'),
            fig('address','TX9 sends 0x26 with a high ninth bit. THR sends an unmarked character in this mode.',
                '通过 TX9 发送 0x26，第九位为高。相同模式下通过 THR 发送的字符不带标记。'),
            text(t('Configure the receiver','配置接收端'),t(
                'Before mode entry write XADDR = 0x30, AMASK = 0xF0, ADDR2 = 0x65 and ACTRL = 0x03. Select XMODE = 0x32 for nine-bit filtering with broadcast. The primary comparison uses only mask bits set to one.',
                '进入模式前依次写 XADDR = 0x30、AMASK = 0xF0、ADDR2 = 0x65、ACTRL = 0x03。写 XMODE = 0x32 开启九位过滤和广播。主地址仅比较掩码为一的位。')),
            table([125,125,250],t(('Marked address','Next byte','Receive queue'),('带标记地址','随后数据','接收队列')),[
                ('0x44','0x01',t('No match. Discard both.','不匹配，均丢弃。')),
                ('0x3B','0x02',t('Primary match. Keep only 0x02.','主地址匹配，仅保留 0x02。')),
                ('0x65','0x03',t('Secondary match. Keep only 0x03.','第二地址匹配，仅保留 0x03。')),
                ('0xFF','0x05',t('Broadcast. Keep only 0x05.','广播匹配，仅保留 0x05。'))]),
            text(t('Reading the mark','读取标记'),t(
                'For address delivery clear ACTRL.PAYLOAD before entering the mode. RX9.HEAD describes the next entry. RX9.TAKEN follows RXTAKE and belongs to the captured byte.',
                '需要保留地址字节时，进入模式前清除 ACTRL.PAYLOAD。RX9.HEAD 对应当前队首，RX9.TAKEN 对应最近一次 RXTAKE 捕获的字节。')))
    if c['sir']:
        add(modes,t('Infrared pulse encoding','红外脉冲编码'),
            fig('infrared','SIR encoding of 0xA6. Labels show logical UART bits. The trace shows the electrical TX output.',
                '0xA6 的 SIR 编码。上方为逻辑 UART 位，下方为 TX 引脚电平。'),
            text(t('Pulse width','脉冲宽度'),t(
                'Set IRCTRL = 0 before selecting XMODE = 4. Each zero, including start, produces a high pulse lasting three sample ticks. The trace uses six SCLK cycles out of 32 per bit. Idle and stop remain low.',
                '先将 IRCTRL 清零，再写 XMODE = 4。起始位及每个逻辑零产生持续三个采样节拍的高脉冲。图中每位有 32 个 SCLK 周期，高脉冲占 6 个。空闲与停止位保持为低。')),
            text(t('Receiver polarity','接收极性'),t(
                'The receiver expects active-low pulses. For IRCTRL = 0x06 the qualified path requires two consecutive low samples. Verify the optical front end and its polarity. Connecting TX directly to RX does not model optical conversion.',
                '接收端期望低有效脉冲。IRCTRL = 0x06 时，脉冲过滤通路要求连续两个低电平采样。请核对外部光电转换与极性。直接短接 TX 和 RX 无法模拟光电转换。')),
            text(t('Internal loopback','内部回环'),t(
                'IRCTRL.LOOP routes the inverted encoder output internally and holds the TX pin low. Exit the mode before changing IRCTRL.',
                'IRCTRL.LOOP 将编码结果反相后送入内部接收通路，同时外部 TX 保持低电平。调整 IRCTRL 前先退出扩展模式。')))
    if c['lin']:
        add(modes,t('LIN header and frame checks','LIN 帧头与校验处理'),
            text(t('Subscriber example','订阅接收示例'),t(
                'Program LINCFG = 0x02 in normal mode and then XMODE = 0x08. Watch XSTAT for break, sync and lock. After a valid sync the measured divider takes effect. Read LINDH, LINDL and LINFR before the next sync.',
                '在普通模式下写 LINCFG = 0x02，再写 XMODE = 0x08。在 XSTAT 查看间隔、同步和锁定状态。有效同步后测得的分频值生效。下次同步前读取 LINDH、LINDL 和 LINFR。')),
            table([107,113,280],t(('Field','Example','Interpretation'),('字段','示例','含义')),[
                ('SYNC','0x55',t('Timing is measured across the transitions.','根据跳变间隔测量速率。')),
                ('PID','0x92',t('ID 0x12 with parity bits P1 = 1, P0 = 0.','标识符 0x12，校验位 P1 = 1、P0 = 0。')),
                ('DATA','0x10  0x20',t('Two bytes selected by LINCFG.','LINCFG 指定两个数据字节。')),
                ('CHECK','0x3D',t('Enhanced checksum includes PID.','增强校验和包含 PID。'))]),
            text(t('Interpreting the result','判断结果'),t(
                'For this example the folded sum is 0xC2. Its complement is 0x3D. A classic checksum excludes PID and gives 0xCF. Diagnostic IDs 0x3C and 0x3D require eight bytes and classic checksum. IDs 0x3E and 0x3F are rejected.',
                '本例折叠进位后的和为 0xC2，按位取反为 0x3D。经典校验和不包含 PID，结果为 0xCF。诊断标识符 0x3C 和 0x3D 要求八个字节及经典校验和。0x3E 和 0x3F 会被拒绝。')),
            text(t('Event lifetime','事件保留'),t(
                'Check LINSTAT.PASS and error bits with LINPID. Save the status before writing ones to clear events. A new break or RX flush can abort an active frame. The monitor never schedules network traffic.',
                '结合 LINPID 检查 LINSTAT.PASS 和错误位。先保存状态，再向事件位写一清除。新间隔场或接收清空操作可中止当前帧。监听器不负责网络调度。')))
    if 6 in base:
        include(6,modes)
    include(7,integration)
    include(8,integration)
    if 9 in base:
        include(9,integration)
    include(10,integration,text(t('Waveform reproducibility','复现时序图'),t(
        'The manual generator runs manual_trace.sv against the selected sim.f with Icarus Verilog. timing.json records sampled pins, the bench digest and clock periods. Sample columns are discrete observations before rising edges. They do not measure propagation delays.',
        '手册生成器使用 Icarus Verilog 和选定实例的 sim.f 运行 manual_trace.sv。timing.json 保存引脚采样、测试平台摘要与时钟周期。图中的采样列反映时钟上升沿前的离散观测，不测量传播延迟。')))
    register_guide(add,regs,zh,t,text,table,registers,depth)
    figures={}
    chapters=list(dict.fromkeys(group for group,*_ in pages))
    for group,_,_,blocks,_ in pages:
        for i,(kind,*args) in enumerate(blocks):
            if kind=='figure':
                figures[group]=figures.get(group,0)+1
                ref=f'{chapters.index(group)+1}-{figures[group]}'
                blocks[i]=kind,args[0],t('Figure ','图 ')+ref+'    '+args[1]
    return pages


def rates():
    result=[]
    for target in (9600,115200,1000000,3125000):
        q=round(16*100000000/target)
        actual=16*100000000/q
        result.append((str(target),str(q>>8),str(q&255),f'{actual:.2f}',f'{1e6*(actual/target-1):+.2f}'))
    return result

def register_guide(add,regs,zh,t,text,table,guide,depth):
    areas=[
        (0x00,0x40,t('Data path and control','数据通路与控制'),t('Data, format, interrupts, FIFOs','收发、格式、中断与队列')),
        (0x44,0x90,t('Identification and test','标识与测试'),t('Device ID, capacity, shadow controls','器件标识、容量与独立控制位')),
        (0x94,0xC0,t('Options and addressing','可选功能与寻址'),t('Flow, DMA, protocol and address','流控、DMA、协议与寻址')),
        (0xC4,0xFC,t('Protocol and capabilities','协议与能力'),t('LIN, direction, filters and options','LIN、方向、过滤器与选项'))]
    grouped=list(reference.groups(regs,zh,depth))
    summary=[]
    indexed=[]
    inactive=[]
    for low,high,section,usage in areas:
        rows=[]
        details=[]
        for title,entries in grouped:
            selected=[entry for entry in entries if low<=int(entry[1].split('   /   ')[1],16)<=high]
            enabled=[]
            for entry in selected:
                _,header,bank,reset,*_=entry
                key,offset,perm,label=header.split('   /   ')
                rows.append((offset,key,label,perm,reset,bank))
                if bank==t('disabled','未启用'):
                    inactive.append((header,reset))
                else:
                    enabled.append(entry)
            if enabled:
                offsets=[r[1].split('   /   ')[1] for r in enabled]
                details.append((title,' - '.join(dict.fromkeys([offsets[0],offsets[-1]])),enabled))
        if not rows:
            continue
        span=' - '.join(dict.fromkeys([rows[0][0],rows[-1][0]]))
        summary.append((section,span,str(len({r[0] for r in rows})),usage))
        indexed.append((section,span,rows,details))
    active=[r for r in regs if r[3]!='disabled']
    aliases=len(active)-len({r[1] for r in active})
    windows=len({r[1] for r in active})
    add(guide,t('Register overview','寄存器总览'),
        text(t('Map for this instance','本实例的地址空间'),t(
            f'The APB target decodes a 256-byte window. This profile implements {len(active)} register names at {windows} active offsets. The {aliases} additional names share addresses selected by the access direction or LCR.DLAB. Each access transfers one byte.',
            f'APB 从接口使用 256 字节的地址窗口。本实例在 {windows} 个有效偏移上实现 {len(active)} 个寄存器名。其中 {aliases} 个别名由读写方向或 LCR.DLAB 区分，每次访问传输一个字节。')),
        table([145,92,58,205],t(('Group','Byte offsets','Slots','Purpose'),('功能组','字节偏移','槽位数','用途')),summary,kind='map'),
        text(t('Reading the map','查表方法'),t(
            'Select a row to open the corresponding index. Slot counts include inactive addresses listed for this profile. Gaps inside a range are reserved. The index shows reset values, access direction and selection conditions. Select an active register to see its fields.',
            '选择表格行可跳转到对应索引。槽位数包含本实例列出的未启用地址。范围内未列出的地址为保留地址。索引列出复位值、读写属性及访问条件，选择已启用的寄存器名可查看位域。')),
        text(t('Before the first access','首次访问前'),t(
            'Check ID, VERSION and the capability registers against the generated header. With DLAB clear, writing 0x00 queues data in THR and reading 0x00 consumes RBR. With DLAB set, both operations access DLL instead.',
            '先对照实例头文件核对 ID、VERSION 和能力寄存器。DLAB 为零时，写 0x00 通过 THR 发送数据，读 0x00 从 RBR 取出数据。DLAB 置位后，相同地址的读写均访问 DLL。')),
        text(t('Polling and side effects','轮询与读副作用'),t(
            'Poll FLAGS for room, data and busy status. Reading USR acknowledges busy writes. A read of RXTAKE can consume a character. Serialize accesses that change the divisor bank or update a snapshot.',
            '轮询 FLAGS 判断发送空位、可读数据和忙状态。读取 USR 会应答忙时写入事件，读取 RXTAKE 可能消耗一个字符。切换分频窗口或更新快照期间应独占访问。')))
    add(guide,t('Address decoding and access rules','地址译码与读写规则'),
        text(t('Byte offsets','字节偏移'),t(
            'Add the listed offset to the base address exactly once. At base 0x4000_0000 the LCR address is 0x4000_000C. The peripheral takes paddr[7:0]. Decode higher address bits externally. The stride is four bytes, with payload in bits 7 to 0.',
            '将表中的字节偏移与基地址直接相加。若基地址为 0x4000_0000，则 LCR 地址为 0x4000_000C。外设接收 paddr[7:0]，高位地址由外部译码。相邻地址间隔四字节，数据位于最低八位。')),
        table([100,100,145,155],t(('Offset','DLAB','Read','Write'),('字节偏移','DLAB','读操作','写操作')),[
            ('0x00','0','RBR','THR'),('0x00','1','DLL','DLL'),('0x04','0','IER','IER'),
            ('0x04','1','DLM','DLM'),('0x08','0 / 1','IIR','FCR'),
            ('0x34','0','FRAC',t('Ignored','忽略')),('0x34','1','FRAC','FRAC')]),
        text(t('Access notation','读写属性'),t(
            'R means read, W means write and RW allows both. A register with mixed fields can include read-only bits. Write only the intended mask to fields cleared by writing a one. RSVD marks reserved bits. Write zero to these bits and ignore them on read.',
            'R 表示读，W 表示写，RW 表示可读写。混合属性寄存器中可能含有只读位。对于写一清零的字段，仅向需要清除的位写一。RSVD 表示保留位，写零，读时忽略。')),
        text(t('Reset and availability','复位与可用性'),t(
            'Reset is shown as a byte and as individual bits. A dash indicates no defined reset data. Write-only values represent control state. An inactive slot reads zero and ignores writes. Missing slots are outside the instance map. Use capability bits before accessing optional controls.',
            '复位值按十六进制字节和二进制位列出。短横线表示未定义复位数据。只写寄存器列出复位后的控制状态。标为未启用的槽位读零并忽略写入。未列出的槽位不属于本实例的寄存器表。访问可选控制前先检查能力位。')))
    for section,span,rows,details in indexed:
        add(guide,section+t(' index','索引'),table([55,82,167,47,52,97],
            t(('Offset','Register','Function','I/O','Reset','Condition'),('偏移','寄存器','功能','属性','复位','条件')),rows,kind='index'),
            sub=span,branch=section)
        for title,offsets,entries in details:
            if entries[0][1].split()[0]=='IIR':
                entries.insert(1,table([64,64,64,77,75,74,82],
                    ('0x6','0x4','0xC','0x2','0x0','0x7','0x1'),
                    [t(('Line error','RX trigger','RX timeout','TX low','Modem','Busy write','None'),
                       ('线路错误','接收触发','接收超时','发送低水位','输入变化','忙时写入','无中断'))]))
            add(guide,title,*entries,sub=offsets,branch=section)
    if inactive:
        add(guide,t('Inactive register slots','未启用的寄存器槽位'),
            text(t('Fixed readback','固定读值'),t(
                'This profile retains the following addresses with no active fields. Each returns zero and ignores writes. Other, absent controls may reject a write. Check XCAP and PCAP before configuration.',
                '本实例保留下列地址，未实现其功能字段。这些地址读回零，写入无效。其他缺失的控制寄存器可能拒绝写入。配置前先核对 XCAP 和 PCAP。')),
            table([420,80],t(('Register   /   offset   /   access   /   function','Reset'),('寄存器   /   偏移   /   属性   /   功能','复位值')),inactive))

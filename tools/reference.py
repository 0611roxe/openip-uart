"""Human register titles. All addresses, bit positions and reset values come from the kit."""
from . import chinese, field_notes

GROUPS = (
    ('Data window and divisor latches','收发数据窗口与整数分频','RBR THR DLL DLM IER'),
    ('Interrupt identification and FIFO control','中断识别与队列控制','IIR FCR'),
    ('Line format and modem control','帧格式与调制解调器控制','LCR MCR'),
    ('Line and modem status','线路与调制解调器状态','LSR MSR SCR'),
    ('Receive snapshot','接收快照与字符状态','RXTAKE RXDATA'),
    ('FIFO status and occupancy','队列状态与占用量','FLAGS TXCOUNT RXCOUNT'),
    ('Baud, flow and software reset','分频微调、流控与软复位','FRAC FLOW TXMARK RESET'),
    ('Device identity and capabilities','器件标识与基本能力','ID VERSION CAP'),
    ('Capacity and upper bits','容量与计数高位','DEPTH DEPTH_H TXCOUNT_H RXCOUNT_H TXMARK_H'),
    ('Bus and peripheral capabilities','总线与外设能力','CAP2 BUSCFG'),
    ('FIFO and break controls','队列控制与持续低电平','SFCR SFEN STRIG SBREAK'),
    ('Busy status and register banks','忙状态、窗口切换与回环','USR SBANK SLOOP'),
    ('FIFO diagnostic access','队列诊断与测试入口','FTEST RXIN TXOUT'),
    ('RTS, DMA policy and addressing','RTS 门限、DMA 策略与地址前缀','RTSMARK RTSMARK_H DMASEL TXADDR'),
    ('Transmit control and protocol capabilities','发送控制与协议能力','HTX DMASA XCAP'),
    ('Protocol selection and status','协议选择与状态','XMODE XSTAT'),
    ('Nine-bit address and data','九位地址与数据标记','XADDR TX9 RX9'),
    ('LIN rate and RS-485 guards','LIN 测速与 RS-485 保护间隔','LINDL LINDH LINFR RSLEAD RSTAIL'),
    ('LIN frame monitoring','LIN 帧监听','LINCFG LINSTAT LINPID'),
    ('Direction and infrared control','方向与红外控制','XDIR IRCTRL'),
    ('Address filtering','地址过滤','AMASK ADDR2 ACTRL'),
    ('Interface and option discovery','接口能力与可选特性识别','PCAP OPTSTAT'),
)

LABELS = """
RBR|Receiver buffer|接收缓冲
THR|Transmit holding register|发送保持
DLL|Divisor low byte|整数分频低字节
DLM|Divisor high byte|整数分频高字节
IER|Interrupt enables|中断使能
IIR|Interrupt identification|中断识别
FCR|FIFO control|队列控制
LCR|Line control|线路控制
MCR|Modem control|调制解调器控制
LSR|Line status|线路状态
MSR|Modem status|调制解调器状态
SCR|Scratch byte|软件暂存
RXTAKE|Receive status and pop|接收状态与出队
RXDATA|Captured receive byte|接收字节快照
FLAGS|Polling status and transmit loss|轮询状态与发送丢失
TXCOUNT|Transmit count|发送计数
RXCOUNT|Receive count|接收计数
FRAC|Fractional divisor|小数分频
FLOW|Automatic flow control|自动流控
TXMARK|Transmit threshold|发送低水位
RESET|Software reset key|软复位密钥
ID|Device identifier|器件标识
VERSION|Register interface version|寄存器接口版本
CAP|Base capabilities|基础能力
DEPTH|FIFO depth low byte|队列深度低字节
DEPTH_H|FIFO depth upper bits|队列深度高位
TXCOUNT_H|Transmit count snapshot|发送计数高位快照
RXCOUNT_H|Receive count snapshot|接收计数高位快照
TXMARK_H|Transmit threshold upper bits|发送门限高位
CAP2|Additional capabilities|附加能力
BUSCFG|Bus width and synchronizers|总线宽度与同步级数
SFCR|FIFO control readback|队列控制回读
SFEN|FIFO enable|队列使能
STRIG|Receive trigger|接收触发门限
SBREAK|Transmit break|持续低电平控制
USR|Busy status and acknowledgement|忙状态与中断应答
SBANK|Divisor window selection|分频窗口选择
SLOOP|Internal loopback|内部回环
FTEST|FIFO test mode|队列测试模式
RXIN|Receive test injection|接收测试注入
TXOUT|Transmit test readback|发送测试读出
RTSMARK|RTS threshold|RTS 门限
RTSMARK_H|RTS threshold upper bits|RTS 门限高位
DMASEL|DMA request policy|DMA 请求策略
TXADDR|Automatic address prefix|自动地址前缀
HTX|Pause transmission|暂停发送
DMASA|Software DMA acknowledgement|DMA 软件应答
XCAP|Protocol capabilities|协议能力
XMODE|Serial mode selection|串行模式选择
XSTAT|Mode and event status|模式与事件状态
XADDR|Primary address|主地址
TX9|Marked transmit byte|带标记的发送字节
RX9|Receive address marks|接收地址标记
LINDL|Measured divisor low byte|测量分频低字节
LINDH|Measured divisor high byte|测量分频高字节
LINFR|Measured fractional divisor|测量分频小数部分
RSLEAD|Driver lead interval|驱动提前间隔
RSTAIL|Driver hold interval|驱动保持间隔
LINCFG|Frame length and checksum|帧长度与校验和
LINSTAT|LIN frame events|LIN 帧事件
LINPID|Protected identifier|受保护标识符
XDIR|Transceiver direction|收发器方向
IRCTRL|Infrared path control|红外通路控制
AMASK|Primary address mask|主地址掩码
ADDR2|Secondary address|第二地址
ACTRL|Address filter control|地址过滤控制
PCAP|Interface capabilities|接口能力
OPTSTAT|Option capabilities and state|选项能力与状态
"""
NAMES = {key:(en,zh) for key,en,zh in (line.split('|') for line in LABELS.strip().splitlines())}


def field_layout(fields):
    cursor=8
    for field in fields:
        bits,label=field.split()
        positions=bits.split(':')
        hi,lo=int(positions[0]),int(positions[-1])
        if hi!=cursor-1 or not 0<=lo<=hi:
            raise ValueError(fields)
        yield bits,label,hi-lo+1
        cursor=lo
    if cursor:
        raise ValueError(fields)


def groups(regs,zh,depth):
    by_key={r[0]:r for r in regs}
    emitted=[]
    for en,cn,names in GROUPS:
        selected=[by_key[k] for k in names.split() if k in by_key]
        if not selected:
            continue
        title=cn if zh else en
        entries=[]
        for name,word,perm,bank,reset,desc,fields in selected:
            emitted.append(name)
            if bank=='disabled':
                fields=['7:0 RSVD']
            if zh:
                desc='读回零，写入无效。' if bank=='disabled' else chinese.REG[name]
                bank={'disabled':'未启用','always':'始终可用','constant':'常量','extension':'扩展',
                      'write DLAB=1':'写入时 DLAB=1'}.get(bank,bank)
            value=('不适用' if zh else 'n/a') if reset=='—' else '0x'+reset
            header=f'{name}   /   0x{word*4:02X}   /   {perm}   /   '+NAMES[name][zh]
            layout=list(field_layout(fields))
            notes=field_notes.explain(name,layout,depth,zh)
            if name=='IIR':
                desc=('For example, 0xC2 indicates FIFO mode and a TX interrupt. The read acknowledges TX. Recheck IIR after service. The ID codes below are in descending priority order.',
                      '例如，读到 0xC2 表示已启用 FIFO，且本次读取已应答发送中断。处理后应重新查询 IIR。下表按优先级从高到低列出 ID 编码。')[zh]
            elif name=='FCR':
                desc=('Write 0x07 to enable and clear both queues. To select half capacity without clearing active FIFOs, write 0x81. Read SFCR to verify the setting.',
                      '初始化写 0x07 启用并清空队列。若已启用 FIFO，写 0x81 可将接收门限设为容量的一半且保留队列内容。通过 SFCR 核对配置。')[zh]
            elif name=='LCR':
                desc=('In normal UART mode a busy write can change BC only. Retry at idle and verify the value. Clear DLAB before accessing data.',
                      '普通串口模式下，忙时写入只能改变 BC，其余位保持原值。空闲后应重试并回读核对。访问数据前须清除 DLAB。')[zh]
            elif name=='MCR':
                desc=('In loopback all four modem outputs stay high. The internal status inputs follow the control bits.',
                      '内部回环期间，四个外部调制解调器输出均为高电平，内部状态输入由相应控制位决定。')[zh]
            entries.append(('reg',header,bank,value,desc,layout,notes))
        yield title,entries
    if emitted!=[r[0] for r in regs]:
        raise ValueError('Register index differs from generated schema')

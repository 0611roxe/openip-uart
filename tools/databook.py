"""Bilingual Markdown, HTML and deterministic PDF from the same selected instance model."""
from html import escape
from hashlib import sha256
from pathlib import Path
import json
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics, pdfdoc
from reportlab.pdfbase.ttfonts import TTFont
import os
import re
import subprocess
from . import chinese, handbook, timing
from .brand import INK, RUST, MUTED, ORANGE, RULE, LOGO, logo_form

def chapters(p, regs, zh, signals):
    c = p['config']
    d = c['depth']
    width = c['sync_stages']
    r = {row[0]:row for row in regs}
    opt = r['OPTSTAT'][4] if 'OPTSTAT' in r else '00'
    enabled = ', '.join(k for k in ('rs485','nine','sir','lin','fast_wake','independent_rts',
                                     'dma_modes','auto_address') if c[k]) or 'None'
    pages = []
    def page(label,title,*sections):
        pages.append((label,title,sections))
    page('01   /   CONFIGURATION','Instance summary',
         ('Compiled hardware',f'{p["name"]} uses a 32-bit APB4 interface with independent PCLK and SCLK domains. Each direction has a {d}-character FIFO. Reset selects the single-character path. Enable FIFO mode in FCR before using the queues.'),
         ('Identity',f'Top module uart_platform. XCAP 0x{r["XCAP"][4]}. PCAP 0x{r["PCAP"][4]}. Option mask 0x{opt}. VERSION = 0x12 identifies the register interface. The package version is {p["version"]}.'),
         ('Protocol and option switches',enabled+'. All extensions start inactive. The wake sampling path is fixed during generation.'),
         ('Design files','Use files.f for synthesis and sim.f for simulation from the kit directory. The component and its APB4 definitions are in out/ipxact. The C11 driver uses sw/include and sw/src. The register schema is spec/registers.json.'),
         ('Integration boundary','Digital IP only. Supply a transceiver, pad logic, clock gate implementation, reset distribution and timing constraints for the target technology. Verify the selected configuration before use.'))
    page('02   /   INTERFACE','Port and bus contract',
         ('APB4 target','Drive psel with address and controls in setup, then assert penable. Hold paddr[7:0], pwrite, pwdata[31:0], pstrb[3:0] and pprot[2:0] stable through the edge that accepts pready. Sample prdata[31:0] or pslverr at completion. The bridge permits one outstanding access.'),
         ('Data lanes','Registers occupy the low byte of aligned words. Read with PSTRB zero. For writes use 0x1. Upper lanes alone have no effect. Misalignment, invalid protection, strobed reads and locked writes return errors. An error response suppresses the register read or write.'),
         ('Protection and waits',f'Protection {p["bus"]["protection"]}. Policy 0 accepts all attributes, 1 allows privileged data (1 or 3), and 2 allows privileged secure data (1). Resource timeout is {p["bus"]["timeout"]} SCLK cycles. Zero disables waits. Bridge synchronization adds latency independently.'),
         ('Serial and modem','uart_rx is asynchronous. uart_tx idles high. The modem inputs cts_n, dsr_n, ri_n and dcd_n are active low. Tie unused inputs high. Outputs are rts_n, dtr_n, out1_n and out2_n. irq is active high in PCLK. baud_tick, tx_idle and rx_idle originate on the serial side.'),
         ('Direction','rs485_de is active high and rs485_re_n is active low. Without RS-485 both outputs are tied low. The pins drive an external transceiver.'))
    page('04   /   SERVICES','Interrupts, flow and DMA',
         ('Interrupt order','Read IIR bits 3:0. In descending priority the causes are line status (6), RX trigger (4), RX timeout (12), TX low (2), modem (0), busy write (7) and none (1). Recheck after servicing each source. The PCLK synchronization adds delay.'),
         ('Acknowledgement','Reading IIR for cause 2 acknowledges TX. Read LSR for line errors and MSR for modem changes. Drain RX or clear its queue for receive service. Read USR to acknowledge a busy write. FLAGS reads have no such side effect.'),
         ('Queue policy',f'RX trigger codes 0 to 3 select 1, {d//4}, {d//2} and {d-2} characters. TX requests use occupancy at or below TXMARK. Write an upper threshold first if present. Read the low count before the high count. Exclude competing readers during the snapshot.'),
         ('DMA and flow','Use dma_tx_req_n, dma_rx_req_n, dma_tx_single_n and dma_rx_single_n with active-low acknowledgements dma_tx_ack_n and dma_rx_ack_n synchronous to SCLK. Tie unused acknowledgements high. Complete data movement before acknowledgement. DMASA acknowledges both directions. FLOW selects automatic CTS and RTS.'),
         ('Full and empty access','With resource waits enabled an empty RBR or full THR can time out. With waits disabled a completed write can still lose data. Check TXLOST. A newly available slot wins on the deadline.'))
    sections = []
    if c['rs485']:
        sections.append(('RS-485','Configure RSLEAD and RSTAIL in sample ticks before entering mode 1. XDIR modes 0 to 3 drive DE and /RE from bits 0 and 1. Mode 4 follows active RTS. Mode 5 enables automatic duplex. Enqueue completion does not imply immediate DE assertion. Measure guards at the pins.'))
    if c['nine']:
        sections.append(('Nine-bit addressing','Select mode 2. TX9 writes marked bytes. THR writes ordinary bytes. RX9 records the head and captured marks. FILTER requires nine-bit mode. BCAST requires FILTER. Program XADDR, AMASK, ADDR2 and ACTRL in normal mode. Payload-only filtering suppresses the matched address.'))
    if c['sir']:
        sections.append(('SIR','Mode 4 enables optical pulses. IRCTRL selects internal loopback or qualified low pulses. MINUS1 encodes the minimum consecutive low samples minus one. Verify optical conversion and distortion externally.'))
    if c['lin']:
        sections.append(('LIN monitoring','Mode 8 monitors break, sync, baud, protected identifier and frame status. Set length 1 to 8 in LINCFG for subscriber checks. Use LINSTAT and LINPID together. The host owns scheduling, network policy and response generation.'))
    if sections:
        page('05   /   SERIAL MODES','Protocol selection',
             ('Entry conditions','Start in ordinary 8N1 with loopback, automatic flow and break off. Enter at idle. Only compiled modes are legal. RS-485 and nine-bit operation may coexist. SIR and LIN are exclusive. Read XSTAT.REJECT after configuration. Return XMODE to zero before changing setup.'),*sections)
    sections=[]
    if c['independent_rts']:
        sections.append(('Independent RTS','Use uart_safe_rts_mark. Program RTSMARK_H before RTSMARK. Zero tracks the RX trigger. The maximum is depth minus one.'))
    if c['dma_modes']:
        sections.append(('DMA policy','Use uart_safe_dma_mode at idle with empty queues. DMASEL = 0 holds requests through acknowledgement. Value 1 updates the requests from queue levels each active clock. A change clears all four requests.'))
    if c['auto_address']:
        sections.append(('Address prefix','Enable FIFO and nine-bit mode. Call uart_safe_start9 then uart_safe_data9 under exclusive ownership. Writing TXADDR arms OPTSTAT bit 7. An accepted THR queues a marked address then the first byte. TX flush, mode write or reset cancels a pending prefix. Legacy transmit APIs return UART_BUSY while armed.'))
    if c['fast_wake']:
        sections.append(('Always-on receive sampling','The main receiver reuses the second SCLK synchronizer stage. Time this path into the gated core. Verify first-frame acquisition at the actual clock ratio, baud error and jitter.'))
    if sections:
        page('06   /   OPTIONS','Selected enhancements',*sections)
    page('07   /   FIRMWARE','Driver and fault handling',
         ('Driver contract','Use the matched uart_safe.h and the three sw/src C files. Provide a byte transfer callback with terminal error reporting, a nonblocking lock and an unlock callback. Share one zero-initialized uart_device. Serialize the interrupt handler, DMA and external producers.'),
         ('Start and recover','uart_safe_init checks the hardware at idle before writing. A capability mismatch returns UART_UNSUPPORTED or a verification error. UART_AGAIN means retry when ready. UART_BUSY signals a conflicting access or state. On a failed write check recovery. Use uart_safe_reset and reinitialize before further traffic.'),
         ('Ownership','The lock covers a single API call. Keep multi-call sequences exclusive. The legacy uart_port API cannot propagate bus errors. Stop other producers before changing configuration. Use uart_safe_normal to leave extension mode and release the driver.'),
         ('Access boundaries','Unimplemented enhancement slots between 0x94 and 0xA0 read zero and ignore valid writes. Missing protocol controls between 0xE4 and 0xF4 reject low-byte writes. Do not probe capabilities by writing reserved locations.'),
         ('Troubleshooting','Check both clocks, reset release and access policy first. If TX is silent, check divisor, DLAB, FIFO halt, break and CTS. For missing RX verify line polarity, format, overrun and optional filters.'))
    page('08   /   INTEGRATION','Clocks, resets and storage',
         ('Clock crossings',f'PCLK and SCLK may be asynchronous. Requests, acknowledgements and interrupt levels use {width} stages. Constrain the 24-bit command and 9-bit response bundles with finite flight times. Resolve every collection in platform.sdc on the target netlist. Never cut all paths between the clocks.'),
         ('Reset domains','Either presetn or sresetn low aborts both sides. The requester must withdraw its transfer. Each domain releases after two local rising edges. Verify minimum pulse width, recovery, removal, skew, reset reconvergence and synchronizer reliability in the target implementation.'),
         ('Sleep and test','Keep SCLK running. Drive sleep_req, wake_req and test_en synchronous to SCLK. Keep them low during ordinary use. Wait for sleep_ack before relying on clock stop. After wake_pending, clear sleep_req. For first-frame-sensitive traffic wake early. Use a characterized low-latch gate and time both sides.'),
         ('Storage',f'{p["banks"]} abstract 512 x 32 SRAM banks. Bind rtl/leaf.sv to the target synchronous macro and check read latency and collisions. sim/model.sv is for simulation.' if p['banks'] else 'The queues use registers. Unreset data is qualified by queue state. Never infer valid data from an empty entry.'),
         ('Power intent','constraints/uart.upf describes one powered domain. The integration supplies VDD and VSS. Verify clock gating, IO delays, resets, test mode and power intent for the selected cell library. No physical signoff is implied.'))
    if c['depth']>128 and p['mbist']!='none':
        page('09   /   MEMORY TEST','Destructive memory test',
             ('Entry','Hold mbist_mode stable through reset release. The controller samples it once on SCLK. Check mbist_active. UART remains in reset and APB accesses return errors during destructive test.'),
             ('Operation','Pulse mbist_start synchronously. The March C- sequence issues 5120 memory commands per bank in parallel and drains the final read. Wait for mbist_done after mbist_busy.'),
             ('Diagnostics','mbist_failed records failing banks. mbist_row and mbist_step report the first detected mismatch. Reset with mbist_mode low to resume normal operation. A digital fault injection test does not qualify a physical macro.'))
    page('10   /   CHARACTERIZATION','Operating limits',
         ('Baud error','All 3,200 normal receive points per release preset within +/-2% matched the expected data. Extending the sweep to +/-10% produced incorrect data, including errors without status flags. Budget clock error and jitter independently.'),
         ('First frame','The wake sweep has 9,216 points per preset. The standard path showed 154 mismatches on RX-start wake at positive offsets from 32,500 to 40,000 ppm. With fast_wake the same grid showed none. Wake early and validate when the first frame matters.'),
         ('Scope','These observations cover the published presets and stimuli. Recheck custom configurations, electrical conditions, clocks and external transceivers.'))
    if zh:
        text = chinese.sections(p, r, enabled, opt)
        pages = [(tag[:2]+'   /   接口手册',chinese.TITLES[heading],[text[k] for k,_ in entries])
                 for tag,heading,entries in pages]
    return handbook.plan(p,regs,zh,pages,signals)


def font_path():
    override = os.getenv('UART_CJK_FONT')
    path = override or subprocess.check_output(['fc-match','-f','%{file}','Droid Sans Fallback'],text=True)
    if Path(path).name != 'DroidSansFallbackFull.ttf':
        raise ValueError('Install fonts-droid-fallback or set UART_CJK_FONT to DroidSansFallbackFull.ttf')
    return Path(path)


def runs(text, latin):
    for chunk in re.findall(r'[ -~]+|[^ -~]+',text):
        yield (latin if chunk.isascii() else 'DroidCN'),chunk


def width(text, size, font):
    return sum(pdfmetrics.stringWidth(chunk, face, size) for face,chunk in runs(text,font))


def wrap(text,limit=500,size=10.5):
    row=''
    for token in re.findall(r'[!-~]+|.',text):
        if row and width(row+token,size,'Helvetica')>limit-4 and token not in '，。）、':
            yield row.rstrip()
            row=''
        row=(row+token).lstrip()
    if row:
        yield row.rstrip()


BOLD='Helvetica-Bold'
FIELD_RULE='#928B84'


def navigation(pages):
    """Chapter, optional topic and page. All three formats use the same destinations."""
    chapters={}
    for number,(group,title,_,_,branch) in enumerate(pages,3):
        topics=chapters.setdefault(group,{})
        topics.setdefault(branch or title,[]).append((number,title))
    return chapters


def table_targets(kind,rows,pages):
    if kind=='map':
        indices={branch:i for i,(_,_,_,blocks,branch) in enumerate(pages,3)
                 if blocks[0][0]=='index'}
        return [f'page{indices[row[0]]}' for row in rows]
    if kind in ('index','sequence'):
        column=target_column(kind)
        names={b[1].split()[0] for _,_,_,blocks,_ in pages for b in blocks if b[0]=='reg'}
        return ['reg-'+r[column] if r[column] in names else '' for r in rows]
    return ['']*len(rows)


def reset_bits(value):
    return f'{int(value,16):08b}' if value.startswith('0x') else '-'*8


def target_column(kind):
    return {'index':1,'sequence':2}.get(kind,0)


def sequence_caption(rows,zh):
    if rows[0][2]=='ID':
        return ('Table 2-1    Initialization accesses for 115200 baud, 8N1',
                '表 2-1    115200 波特、8N1 模式下的初始化访问序列')[zh]
    return ('Table 2-2    Transmit and receive checks in external loopback',
            '表 2-2    外部回环模式下的收发验证序列')[zh]


class ChapterOutlines(pdfdoc.PDFOutlines):
    def prepare(self,document,canvas):
        super().prepare(document,canvas)
        # ReportLab 4.4 also uses count as a subtree serial number while building
        # the outline. Only the closed chapter roots are initially visible.
        self.count=len(self.mydestinations)


class PDF:
    def __init__(self,dest,title,p,zh,font,info,pages):
        self.doc=canvas.Canvas(str(dest),pagesize=A4,invariant=1,pageCompression=1)
        storage=self.doc._doc
        storage.outline=storage.Outlines=storage.Catalog.Outlines=ChapterOutlines()
        self.doc.setTitle(title+' - '+p['name'])
        self.doc.setAuthor('OpenIP contributors')
        self.doc.setSubject('Standalone dual-clock UART IP')
        self.font=font
        self.info=info
        self.zh=zh
        self.pages=pages
        self.contents=self.t('Contents','目录')
        self.tree=navigation(pages)
        self.sections={}
        for chapter,topics in enumerate(self.tree.values(),1):
            for section,items in enumerate(topics.values(),1):
                for sub,(idx,_) in enumerate(items,1):
                    self.sections[idx]=f'{chapter}.{section}'+(f'.{sub}' if len(items)>1 else '')
        self.register_index=next(i for i,(_,_,_,blocks,_) in enumerate(pages,3)
                                 if any(block[0]=='map' for block in blocks))
        self.doc.showOutline()
        logo_form(self.doc)
        self.masthead(cover=True)
        self.box(48,529,56,5,ORANGE)
        self.line(48,450,56,'OpenIP UART',INK,BOLD)
        self.line(50,402,25,self.t('Databook','使用手册'),RUST,BOLD)
        self.line(50,352,13,'v'+p['version']+'    /    '+p['name'],MUTED,'Courier-Bold')
        self.doc.linkRect('','toc',(48,339,548,540),relative=0,thickness=0)
        self.doc.showPage()
        self.index()

    def t(self,en,cn):
        return cn if self.zh else en

    def box(self,x,y,w,h,color):
        self.doc.setFillColor(HexColor(color))
        self.doc.rect(x,y,w,h,stroke=0,fill=1)

    def line(self,x,y,size,s,color=INK,latin='Helvetica',limit=None):
        cap=min(549-x,limit if limit is not None else 549-x)
        while size>6 and width(s,size,latin)>cap:
            size-=.3
        if width(s,size,latin)>cap+.1 or y<24:
            raise ValueError('PDF overflow: '+s)
        self.doc.setFillColor(HexColor(color))
        for face,chunk in runs(s,latin):
            if face=='DroidCN' and any(ord(c) not in self.font.face.charWidths for c in chunk):
                raise ValueError('Missing PDF glyph in '+chunk)
            self.doc.setFont(face,size)
            self.doc.drawString(x,y,chunk)
            x+=self.doc.stringWidth(chunk,face,size)

    def masthead(self,cover=False):
        size=42 if cover else 30
        self.doc.saveState()
        self.doc.translate(48,797-size/2)
        self.doc.scale(size,size)
        self.doc.doForm('TeamLogo')
        self.doc.restoreState()
        if not cover:
            self.line(90,793,11,'OpenIP UART',INK,BOLD)
            self.line(477,793,10,self.contents+'   /   02',RUST,BOLD)
            self.doc.linkRect('','toc',(470,780,549,816),relative=0,thickness=0)
            self.box(48,769,500,.8,RULE)

    def header(self,number,label):
        self.masthead()
        if number>2:
            self.line(368,793,9.5,self.t('Register index','寄存器索引'),RUST,BOLD)
            self.doc.linkRect('',f'page{self.register_index}',(364,780,457,816),relative=0,thickness=0)
        self.line(48,743,10,label,RUST,BOLD,limit=272)
        self.box(48,56,500,.7,RULE)
        self.box(48,56,26,1.8,ORANGE)
        self.line(48,36,9,self.info,MUTED,'Courier')
        self.line(492,36,9,f'{number:02d}  /  {len(self.pages)+2:02d}',RUST,BOLD)

    def index(self):
        self.doc.bookmarkPage('toc')
        self.header(2,self.t('DOCUMENT GUIDE','阅读指南'))
        self.line(48,696,29,self.contents,INK,BOLD)
        y=639
        for n,(group,topics) in enumerate(self.tree.items(),1):
            items=list(topics.values())
            start,end=items[0][0][0],items[-1][-1][0]
            self.box(48,y-55,500,.6,RULE)
            self.line(48,y,15,f'{n:02d}',RUST,BOLD)
            self.line(95,y,16,group,INK,BOLD)
            self.line(482,y,11,f'{start:02d} - {end:02d}',MUTED,'Courier-Bold')
            samples=list(topics)
            if len(samples)>3:
                samples=[samples[0],samples[len(samples)//2],samples[-1]]
            if group==self.t('Registers','寄存器'):
                samples=[self.t('Overview','总览'),self.t('Access rules','访问规则'),
                         self.t('Address index','地址索引'),self.t('Bit fields','位域说明')]
            for j,row in enumerate(wrap('   /   '.join(samples),440,10)):
                self.line(95,y-22-j*14,10,row,MUTED)
            self.doc.linkRect('',f'page{start}',(48,y-50,548,y+22),relative=0,thickness=0)
            y-=100
        self.line(48,96,10,self.t('Select a chapter here or expand the bookmarks to find a topic.',
                                   '选择章节跳转，或在书签栏逐级展开查看具体内容。'),MUTED)
        self.doc.showPage()

    def bookmark(self,i,group,title,branch):
        chapter=list(self.tree).index(group)+1
        label=f'{chapter:02d}   {group}'
        topics=self.tree[group]
        if i==next(iter(topics.values()))[0][0]:
            key=f'chapter{chapter}'
            self.doc.bookmarkPage(key)
            self.doc.addOutlineEntry(label,key,closed=True)
        level=1
        if branch:
            items=topics[branch]
            label+='   /   '+branch
            if len(items)>1:
                level=2
                if i==items[0][0]:
                    key=f'topic{i}'
                    self.doc.bookmarkPage(key)
                    self.doc.addOutlineEntry(branch,key,level=1,closed=True)
        self.doc.bookmarkPage(f'page{i}')
        self.doc.addOutlineEntry(self.sections[i]+'   '+title,f'page{i}',level=level)
        return label

    def table(self,y,kind,widths,head,rows):
        if kind=='sequence':
            self.line(48,y-6,10,sequence_caption(rows,self.zh),MUTED,BOLD)
            y-=18
        self.box(48,y,500,.85,MUTED)
        targets=['']+table_targets(kind,rows,self.pages)
        for i,row in enumerate([head,*rows]):
            lines=[list(wrap(s,w-10,9)) for s,w in zip(row,widths)]
            h=(8 if kind=='sequence' else 10)+12*max(map(len,lines))
            self.box(48,y-h,500,.65,MUTED if i in (0,len(rows)) else RULE)
            if targets[i]:
                self.doc.linkRect('',targets[i],(48,y-h,548,y),relative=0,thickness=0)
            x=48
            for j,(strings,w) in enumerate(zip(lines,widths)):
                link=bool(targets[i]) and j==target_column(kind)
                for k,s in enumerate(strings):
                    self.line(x+5,y-14-12*k,9,s,MUTED if not i else RUST if link else INK,
                              BOLD if not i or link or not j else 'Helvetica',limit=w-10)
                x+=w
            y-=h
        return y-18

    def register(self,y,header,bank,value,desc,fields,notes):
        key,offset,access,title=header.split('   /   ')
        self.doc.bookmarkHorizontalAbsolute('reg-'+key,y+16)
        self.line(48,y-4,13,key+'    '+title,INK,BOLD,limit=227)
        reset=self.t('Reset','复位值') if access!='W' else self.t('Reset state','复位状态')
        self.line(282,y-4,10,offset+'  /  '+access,INK,'Courier-Bold')
        self.line(360,y-4,9,reset+'  '+value,MUTED,BOLD,limit=98)
        self.line(465,y-4,9,bank,MUTED,limit=82)
        self.line(48,y-19,9,self.t('Bit','位号'),MUTED)
        self.line(48,y-37,9,self.t('Field','字段'),MUTED)
        self.line(48,y-55,9,self.t('Reset','复位'),MUTED)
        doc=self.doc
        doc.saveState()
        x0,step=94,454/8
        doc.setLineWidth(.65)
        doc.setStrokeColor(HexColor(FIELD_RULE))
        doc.rect(x0,y-61,454,37,stroke=1,fill=0)
        doc.line(x0,y-44,548,y-44)
        doc.setFont('Helvetica',9)
        for i,bit in enumerate(reset_bits(value)):
            x=x0+i*step
            if i:
                self.box(x,y-61,.45,17,RULE)
            doc.setFillColor(HexColor(MUTED))
            doc.drawCentredString(x+step/2,y-19,str(7-i))
            doc.setFillColor(HexColor(INK))
            doc.drawCentredString(x+step/2,y-56,bit)
        x=x0
        for _,label,count in fields:
            w=step*count
            if x>x0:
                doc.line(x,y-61,x,y-24)
            face,color=('Helvetica',MUTED) if label=='RSVD' else (BOLD,INK)
            size=max(7.5,min(9,(w-6)/width(label,1,face)))
            doc.saveState()
            doc.translate(x+w/2,y-34-size/3)
            doc.scale(min(1,(w-6)/width(label,size,face)),1)
            doc.setFont(face,size)
            doc.setFillColor(HexColor(color))
            doc.drawCentredString(0,0,label)
            doc.restoreState()
            x+=w
        doc.restoreState()
        y-=77
        for bits,label,body in notes:
            self.line(48,y,9.2,label,MUTED if label=='RSVD' else INK,BOLD,limit=88)
            self.line(140,y,9,'['+bits+']',MUTED,'Courier')
            for row in wrap(body,371,9.6):
                self.line(177,y,9.6,row,limit=371)
                y-=13
            y-=5
        if notes:
            y-=4
        for row in wrap(desc,500,10):
            self.line(48,y,10,row)
            y-=14
        return y-14

    def page(self,i,page,pictures):
        group,title,span,blocks,branch=page
        self.header(i,self.bookmark(i,group,title,branch))
        if span:
            self.line(365,743,10,self.t('Byte offsets','字节偏移')+'    '+span,MUTED,BOLD)
        section=self.sections[i]
        self.line(48,710,18,section,RUST,BOLD,limit=58)
        self.line(116,710,21,title,INK,BOLD)
        y=677
        for block in blocks:
            kind,*args=block
            if kind=='text':
                label,body=args
                self.line(48,y-8,12,label,RUST,BOLD)
                y-=29
                for row in wrap(body):
                    self.line(48,y,10.5,row)
                    y-=15
                y-=14
            elif kind in ('table','map','index','sequence'):
                y=self.table(y,kind,*args)
            elif kind=='figure':
                key,caption=args
                drawing=pictures[key]
                drawing.pdf(self.doc,48,y)
                y-=drawing.h+15
                for row in wrap(caption,500,9.5):
                    self.line(48,y,9.5,row,MUTED)
                    y-=13
                y-=16
            elif kind=='reg':
                y=self.register(y,*args)
            else:
                raise ValueError(kind)
        if y<34:
            raise ValueError(f'Page {i} ({title}) exceeds printable height at {y}')
        self.doc.showPage()


CSS = """
:root{--ink:#272421;--tone:#a63d00;--rule:#e6dbd2;--accent:#ff710d;--pale:#fff0e5}
body{margin:0;color:var(--ink);background:#f7f5f3;font:16px/1.6 system-ui,sans-serif}
main{max-width:1250px;margin:auto;display:grid;grid-template-columns:292px minmax(0,1fr);gap:18px}
header,nav,section{padding:clamp(18px,3vw,38px);background:white}
header{grid-column:1/-1;display:flex;align-items:center;gap:18px;border-bottom:3px solid var(--accent)}
.logo{width:52px;height:52px;flex:none}h1{font-size:clamp(23px,3vw,32px);line-height:1.25;margin:0 0 8px}
header small{display:block;overflow-wrap:anywhere}.links{margin-left:auto}a{color:var(--tone);text-underline-offset:3px}
nav{position:sticky;top:0;max-height:100vh;overflow:auto;padding:20px;box-sizing:border-box}
nav a{font-size:14px;display:block;text-decoration:none;padding:5px 0 5px 14px}
summary{cursor:pointer;font-weight:600;line-height:1.45;padding:10px 0}
summary::marker{color:var(--accent)}nav>details{border-top:1px solid var(--rule)}
nav details details{margin-left:14px;font-size:14px}nav a:hover,summary:hover{color:var(--tone);background:var(--pale)}
nav b{display:block;padding-bottom:14px}section{margin:0 0 18px}h2{margin:10px 0 24px;line-height:1.25}
small,h3{color:var(--tone);font-weight:650}h3{margin:1.6em 0 .4em;scroll-margin-top:12px}
section:target{box-shadow:inset 4px 0 var(--accent)}h3:target{background:var(--pale)}
table{width:100%;border-collapse:collapse;font-size:14px}th,td{text-align:left;padding:8px}
table:not(.fields){border-block:1px solid #615b56}
table:not(.fields) th{border-bottom:1px solid #615b56}table:not(.fields) tbody tr+tr{border-top:1px solid var(--rule)}
figure{margin:20px 0}.caption{font-weight:600}
figure img{width:100%;height:auto}figcaption{color:#615b56;font-size:14px}.scroll{overflow-x:auto}
.fields{table-layout:fixed;font:13px/1.4 monospace;break-inside:avoid}
.fields thead,.fields tbody tr{background:transparent}
.fields .reset td{color:#615b56;font-weight:400}
.bits{display:grid;grid-template-columns:max-content max-content 1fr;gap:8px 16px;font-size:14px}
.bits dt{font-family:monospace;font-weight:bold;overflow-wrap:anywhere}.bits dd{margin:0}.bits dd:nth-of-type(odd){color:#615b56}
.fields th,.fields td{text-align:center;padding:6px 3px}
.fields th,.fields .reserved{color:#615b56;font-weight:400}
.fields th[scope=row]{width:7ch;text-align:left}
.fields td{border:1px solid FIELD_RULE;font-weight:700}
.print-logo{display:none}
@media(max-width:520px){.bits{gap:10px;grid-template-columns:minmax(0,9ch) auto 1fr;font-size:13px}.fields{font-size:12px}.fields td{padding-inline:2px}}
@media(max-width:860px){main{display:block}header{flex-wrap:wrap}.links{margin-left:0}section{margin-top:15px}nav{position:static;max-height:45vh}}
@media print{body{background:white}main{display:block}section{break-before:page}nav,.links{display:none}
header{padding:40px 0}.print-logo{display:block;width:36px;margin-bottom:18px}}
""".replace('FIELD_RULE',FIELD_RULE)


def contents_tree(tree,sections):
    html=[]
    md=[]
    def start(name):
        summary='<details><summary>'+escape(name)+'</summary>'
        html.append(summary)
        md.append(summary+'\n')
    def end():
        html.append('</details>')
        md.append('\n</details>\n')
    for n,(group,topics) in enumerate(tree.items(),1):
        start(f'{n:02d}   {group}')
        for topic,items in topics.items():
            if len(items)>1:
                md.append('')
                start(topic)
            for i,title in items:
                title=sections[i]+'   '+title
                html.append(f'<a href="#page{i}">{escape(title)}</a>')
                md.append(f'- [{title}](#page{i})')
            if len(items)>1:
                end()
        end()
    return html,'\n'.join(md).strip()


def write(target,p,info,pages,zh,font,pictures):
    stem='Databook.zh-CN' if zh else 'Databook'
    other='Databook' if zh else 'Databook.zh-CN'
    switch='English' if zh else '简体中文'
    lang='zh-CN' if zh else 'en'
    title='OpenIP UART 使用手册' if zh else 'OpenIP UART Databook'
    pdf=PDF(target/(stem+'.pdf'),title,p,zh,font,info,pages)
    trace_label=pdf.t('Trace data','波形采样数据')
    mark=f'<img src="{LOGO.name}" alt="eCOS" width="44">'
    links=f'[PDF]({stem}.pdf) · [HTML]({stem}.html) · [{switch}]({other}.md) · [{trace_label}](timing.json)'
    html_tree,md_tree=contents_tree(pdf.tree,pdf.sections)
    md=[mark,f'# {title}',f'`{info}`',links,f'## {pdf.contents}',md_tree]
    html=[f'<!doctype html><html lang="{lang}"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
          f'<title>{title} | {p["name"]}</title><style>{CSS}</style><main id="top"><header>',
          f'<img class="logo" src="{LOGO.name}" alt="eCOS"><div><h1>{title}</h1><small>{escape(info)}</small></div>',
          f'<div class="links"><a href="{stem}.pdf">PDF</a> · <a href="{stem}.md">Markdown</a> · <a href="{other}.html">{switch}</a> · <a href="timing.json">{trace_label}</a></div></header>',
          f'<nav><b>{pdf.contents}</b>',*html_tree,'</nav><article>']
    prev=None
    for i,page in enumerate(pages,3):
        group,heading,span,blocks,branch=page
        pdf.page(i,page,pictures)
        label=f'{list(pdf.tree).index(group)+1:02d}   {group}'
        if group!=prev:
            md.append(f'## {label}')
            prev=group
        if branch:
            label+='   /   '+branch
        if span:
            label+='   /   '+pdf.t('Byte offsets','字节偏移')+'  '+span
        heading=pdf.sections[i]+'   '+heading
        html.append(f'<section id="page{i}"><img class="print-logo" src="{LOGO.name}" alt="eCOS"><small>{escape(label)}</small><h2>{escape(heading)}</h2>')
        md.extend([f'<a name="page{i}"></a>',f'### {heading}'])
        if span:
            md.append('**'+pdf.t('Byte offsets','字节偏移')+'  '+span+'**')
        for kind,*args in blocks:
            if kind=='text':
                sub,body=args
                html.append(f'<h3>{escape(sub)}</h3><p>{escape(body)}</p>')
                md.extend([f'**{sub}**',body])
            elif kind=='figure':
                key,caption=args
                html.append(f'<figure><img src="{key}.svg" alt="{escape(caption)}"><figcaption>{escape(caption)}</figcaption></figure>')
                md.extend([f'![{caption}]({key}.svg)',caption])
            elif kind in ('table','map','index','sequence'):
                _,head,rows=args
                if kind=='sequence':
                    caption=sequence_caption(rows,zh)
                    html.append('<p class="caption">'+escape(caption)+'</p>')
                    md.append('**'+caption+'**')
                html.append('<div class="scroll"><table><thead><tr>'+''.join(f'<th>{escape(x)}</th>' for x in head)+'</tr></thead><tbody>')
                md_rows=[head,['---']*len(head)]
                for row,dest in zip(rows,table_targets(kind,rows,pages)):
                    cells=list(map(escape,row))
                    values=list(row)
                    if dest:
                        j=target_column(kind)
                        cells[j]=f'<a href="#{dest}">{cells[j]}</a>'
                        values[j]=f'[{values[j]}](#{dest})'
                    html.append('<tr>'+''.join(f'<td>{x}</td>' for x in cells)+'</tr>')
                    md_rows.append(values)
                html.append('</tbody></table></div>')
                md.append('\n'.join('| '+' | '.join(row)+' |' for row in md_rows))
            elif kind=='reg':
                header,bank,value,desc,fields,notes=args
                reset=pdf.t('Reset state','复位状态') if '   /   W   /   ' in header else pdf.t('Reset','复位值')
                note=reset+'  '+value+'   /   '+pdf.t('Access condition','访问条件')+'  '+bank
                bits,labels,counts=zip(*fields)
                # Keep byte proportions even on narrow screens. The underscore
                # belongs to the segment before each optional line break.
                cell=max((len(part)+1)/n for name,n in zip(labels,counts)
                         for part in re.findall(r'[^_]+_?',name))
                html.append(f'<h3 id="reg-{header.split()[0]}">{escape(header)}</h3><p>{escape(note)}</p>')
                html.append(f'<div class="scroll"><table class="fields" style="min-width:{8*max(4,cell)+8}ch"><thead><tr>')
                html.append('<th scope="row">'+pdf.t('Bit','位号')+'</th>')
                html.extend(f'<th scope="col">{bit}</th>' for bit in range(7,-1,-1))
                html.append('</tr></thead><tbody><tr><th scope="row">'+pdf.t('Field','字段')+'</th>')
                for field,count in zip(labels,counts):
                    attr=' class="reserved"' if field=='RSVD' else ''
                    name=escape(field).replace('_','_<wbr>')
                    html.append(f'<td colspan="{count}"{attr}>{name}</td>')
                binary=reset_bits(value)
                html.append('</tr><tr class="reset"><th scope="row">'+pdf.t('Reset','复位')+'</th>'+
                            ''.join(f'<td>{v}</td>' for v in binary)+'</tr></tbody></table></div>')
                cells=[]
                offset=0
                for count in counts:
                    cells.append(binary[offset:offset+count])
                    offset+=count
                grid='\n'.join('| '+' | '.join(row)+' |' for row in (
                    [pdf.t('Bit','位号'),*bits],[':---:']*(len(bits)+1),
                    [pdf.t('Field','字段'),*labels],[pdf.t('Reset','复位'),*cells]))
                md.extend([f'<a name="reg-{header.split()[0]}"></a>',f'**{header}**',note,grid])
                if notes:
                    html.append('<dl class="bits">')
                    lines=[]
                    for pos,name,body in notes:
                        html.append(f'<dt>{escape(name)}</dt><dd>[{pos}]</dd><dd>{escape(body)}</dd>')
                        lines.append(f'- `{name} [{pos}]`  {body}')
                    html.append('</dl>')
                    md.append('\n'.join(lines))
                html.append('<p>'+escape(desc)+'</p>')
                md.append(desc)
        html.append(f'<a href="#top">{pdf.contents}</a></section>')
    pdf.doc.save()
    (target/(stem+'.html')).write_text('\n'.join(html+['</article></main></html>'])+'\n')
    (target/(stem+'.md')).write_text('\n\n'.join(md)+'\n')


def render(kit):
    profile=kit/'profile.json'
    spec=kit/'spec/registers.json'
    p=json.loads(profile.read_text())
    regs=json.loads(spec.read_text())
    info=f'{p["name"]}   /   {p["version"]}   /   '+sha256(profile.read_bytes()+spec.read_bytes()).hexdigest()[:16]
    target=kit/'out/databook'
    target.mkdir(parents=True,exist_ok=True)
    (target/LOGO.name).write_bytes(LOGO.read_bytes())
    pictures=timing.build(kit,p)
    signals=handbook.ports(kit)
    font=TTFont('DroidCN',str(font_path()))
    pdfmetrics.registerFont(font)
    for zh in (False,True):
        pages=chapters(p,regs,zh,signals)
        write(target,p,info,pages,zh,font,pictures)


if __name__=='__main__':
    import sys
    render(Path(sys.argv[1]).resolve())

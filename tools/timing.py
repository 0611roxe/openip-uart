"""Record selected top-level pins and draw the same vector diagrams in all formats."""
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import os
import subprocess
import tempfile

from reportlab.lib.colors import HexColor
from .brand import INK, MUTED, RUST, PALE, PAPER

PINS = ('psel penable pwrite pready pslverr uart_tx dma_rx_req_n dma_rx_single_n '
        'dma_rx_ack_n sleep_req sleep_ack wake_req wake_pending rs485_de rs485_re_n irq').split()
CASES = ('read','fault','serial','dma','wake','direction','address','infrared')
GRID = '#D9D7D3'
SIGNAL = '#D65400'


def expect(value, expected, name):
    if value != expected:
        raise ValueError(f'Waveform mismatch for {name}: {value} != {expected}')


def capture(kit, p):
    source = Path(__file__).with_name('manual_trace.sv')
    with tempfile.TemporaryDirectory(dir=kit) as work:
        exe = str(Path(work)/'manual')
        subprocess.run([os.getenv('IVERILOG','iverilog'),'-g2012','-Isim','-f','sim.f',
                        '-s','manual_trace','-o',exe,source], cwd=kit, check=True, timeout=60)
        lines = subprocess.check_output([os.getenv('VVP','vvp'),exe],cwd=kit,text=True,timeout=60).splitlines()
    if 'MANUAL_TRACE_PASS' not in lines:
        raise ValueError('Incomplete timing capture')
    cases = {}
    for row in lines:
        if row.startswith('PIN '):
            _, number, bits = row.split()
            if set(bits)-set('01') or len(bits)!=len(PINS):
                raise ValueError(row)
            tr = cases.setdefault(CASES[int(number)-1],dict.fromkeys(PINS,''))
            for k,v in zip(PINS,bits):
                tr[k] += v
    expected = list(CASES[:5])+[case for key,case in zip(('rs485','nine','sir'),CASES[5:]) if p['config'][key]]
    expect(list(cases),expected,'configuration')
    for name in ('read','fault'):
        trace=cases[name]
        for wire,want in {'psel':'0'+'1'*11+'0','penable':'00'+'1'*10+'0','pwrite':'0'*13,
                          'pready':'0'*11+'10','pslverr':'0'*11+str(int(name=='fault'))+'0'}.items():
            expect(trace[wire],want,wire)
    for key,want in {'dma_rx_req_n':'0'*14+'11','dma_rx_single_n':'0'*14+'11',
                     'dma_rx_ack_n':'1'*13+'011','pready':'0'*11+'10000','irq':'1'*11+'00000'}.items():
        expect(cases['dma'][key],want,key)
    for key,want in {'sleep_req':'011111100','sleep_ack':'001110000',
                     'wake_req':'000010000','wake_pending':'000001110'}.items():
        expect(cases['wake'][key],want,key)
    for name in ('serial','direction','address','infrared'):
        if name not in cases:
            continue
        tx=cases[name]['uart_tx']
        start = tx.index('1' if name=='infrared' else '0')
        bits = frame_bits(name)
        waveform = ''.join(('1'*6+'0'*26 if b=='0' else '0'*32) if name=='infrared' else b*32 for b in bits)
        expect(tx[start:start+len(waveform)],waveform,name)
        if name=='direction':
            expect(cases[name]['rs485_de'],'0'*10+'1'*390+'0'*62,'direction guard')
            expect(cases[name]['rs485_re_n'],'0'*462,'receiver enable')
    data = dict(profile=p['name'], version=p['version'], pclk_ns=10, sclk_ns=10,
                sample='Before each coincident rising edge',bench_sha256=sha256(source.read_bytes()).hexdigest(),
                signals={case:{key:bits for key,bits in columns.items() if key in {
                    'read':'psel penable pwrite pready pslverr', 'fault':'psel penable pwrite pready pslverr',
                    'dma':'psel pready irq dma_rx_req_n dma_rx_single_n dma_rx_ack_n',
                    'wake':'sleep_req sleep_ack wake_req wake_pending',
                    'direction':'uart_tx rs485_de rs485_re_n'}.get(case,'uart_tx').split()}
                    for case,columns in cases.items()})
    (kit/'out/databook/timing.json').write_text(json.dumps(data,sort_keys=True,indent=2)+'\n')
    return cases


def frame_bits(name):
    byte = 0x26 if name=='address' else 0xa6
    return '0'+f'{byte:08b}'[::-1]+('1' if name=='address' else '')+'1'


class Drawing:
    """Small vector vocabulary with coordinates measured from the top left."""
    def __init__(self, height):
        self.h = height
        self.parts = []


    def box(self,x,y,w,h,color):
        self.parts.append(('rect',x,y,w,h,color))

    def text(self,x,y,txt,size=9,color=INK,bold=False):
        self.parts.append(('text',x,y,txt,size,color,bold))

    def path(self,points,color=SIGNAL,size=1.3):
        self.parts.append(('path',points,color,size))

    def pdf(self,doc,x,y):
        for op,*args in self.parts:
            if op=='rect':
                a,b,w,h,c=args
                doc.setFillColor(HexColor(c))
                doc.rect(x+a,y-b-h,w,h,stroke=0,fill=1)
            if op=='text':
                a,b,s,sz,c,bold=args
                doc.setFillColor(HexColor(c))
                doc.setFont('Helvetica-Bold' if bold else 'Helvetica',sz)
                doc.drawString(x+a,y-b,s)
            if op=='path':
                pts,c,sz=args
                doc.setLineWidth(sz)
                doc.setStrokeColor(HexColor(c))
                path=doc.beginPath()
                for i,(a,b) in enumerate(pts):
                    (path.lineTo if i else path.moveTo)(x+a,y-b)
                doc.drawPath(path)
        doc.setLineWidth(1)

    def svg(self):
        rows=[f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 {self.h}" width="1000" height="{2*self.h}" font-family="Arial,sans-serif">']
        for op,*args in self.parts:
            if op=='rect':
                x,y,w,h,c=args
                rows.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{c}"/>')
            if op=='text':
                x,y,s,sz,c,bold=args
                weight=700 if bold else 400
                rows.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{sz}" font-weight="{weight}" fill="{c}">{escape(s)}</text>')
            if op=='path':
                pts,c,sz=args
                coords=' '.join(f'{x:.2f},{y:.2f}' for x,y in pts)
                rows.append(f'<polyline fill="none" stroke="{c}" stroke-width="{sz}" points="{coords}"/>')
        return '\n'.join(rows+['</svg>'])+'\n'


def architecture(profile):
    d = Drawing(185)
    d.box(0,0,500,185,PAPER)
    d.box(9,9,135,167,'#F0EDEB')
    d.box(156,9,335,167,PALE)
    d.text(18,26,'PCLK',10,INK,True)
    d.text(165,26,'SCLK',10,RUST,True)
    def block(x,y,w,label,detail):
        d.box(x,y,w,51,'#FFFFFF')
        d.box(x,y,3,51,SIGNAL if x>140 else INK)
        d.text(x+9,y+20,label,9,INK,True)
        d.text(x+9,y+36,detail,8,MUTED)
    block(18,37,116,'APB4 target','32-bit / byte lane 0')
    block(18,115,116,'IRQ synchronizer','irq')
    block(166,37,114,'Command bridge','request / acknowledge')
    block(166,115,114,'Control & status','interrupts / DMA')
    block(302,37,94,'TX FIFO',str(profile['config']['depth'])+' entries')
    block(302,115,94,'RX FIFO',str(profile['config']['depth'])+' entries')
    block(410,37,72,'Serializer','uart_tx')
    block(410,115,72,'Receiver','uart_rx')
    def arrow(x,y,end):
        sign = 1 if x<end else -1
        d.path([(x,y),(end,y),(end-sign*4,y-3),(end,y),(end-sign*4,y+3)])
    arrow(134,53,166)
    arrow(166,73,134)
    arrow(166,140,134)
    arrow(280,62,302)
    arrow(396,62,410)
    arrow(410,140,396)
    arrow(302,140,280)
    d.path([(224,88),(224,115)])
    return d


def draw_capture(name,signals):
    rows,marker,clock = {
        'read':('psel penable pwrite pready pslverr',11,'PCLK'),
        'fault':('psel penable pwrite pready pslverr',11,'PCLK'),
        'dma':('psel pready irq dma_rx_req_n dma_rx_single_n dma_rx_ack_n',13,'SCLK'),
        'wake':('sleep_req sleep_ack wake_req wake_pending',4,'SCLK'),
    }[name]
    keys=rows.split()
    n=len(signals[keys[0]])
    step=380/n
    d=Drawing(46+len(keys)*25)
    d.text(10,18,clock+' sample',9,MUTED,True)
    mark=105+marker*step
    for k in range(n+1):
        x=105+k*step
        d.path([(x,24),(x,d.h-10)],GRID,.6)
        if k<n:
            d.text(x+step/2-2.3*len(str(k)),18,str(k),8.5,RUST if k==marker else MUTED,k==marker)
    for i,key in enumerate(keys):
        y=34+i*25
        d.text(10,y+10,key,9,INK,True)
        wave(d,105,y,signals[key],step,14)
    d.path([(mark,24),(mark+step,24),(mark+step,d.h-10),(mark,d.h-10),(mark,24)],RUST,.8)
    return d


def wave(d,x,y,bits,step,height):
    points=[(x,y+(bits[0]=='0')*height)]
    previous=bits[0]
    for i,b in enumerate(bits):
        if b!=previous:
            points.extend([(x+i*step,y+(previous=='0')*height),(x+i*step,y+(b=='0')*height)])
        previous=b
    points.append((x+len(bits)*step,y+(previous=='0')*height))
    d.path(points,INK,1.2)


def draw_frame(name,tr):
    direction=name=='direction'
    bits=frame_bits(name)
    labels=['Start']+[f'D{k}' for k in range(8)]+(['Mark'] if name=='address' else [])+['Stop']
    start=tr['uart_tx'].index('1' if name=='infrared' else '0')
    left=0 if direction else start-10
    end=432 if direction else start+len(bits)*32+12
    step=415/(end-left)
    d=Drawing(165 if direction else 105)
    x0=72+(start-left)*step
    d.text(10,22,'Bit',9,MUTED,True)
    d.text(10,d.h-14,'Value',9,MUTED,True)
    for i in range(len(bits)+1):
        x=x0+32*i*step
        d.path([(x,28),(x,d.h-26)],GRID,.65)
        if i<len(bits):
            centre=x+16*step
            d.text(centre-2.1*len(labels[i]),22,labels[i],8.5,INK,True)
            d.text(centre-2.5,d.h-14,bits[i],9,INK)
    for i,key in enumerate(['uart_tx']+(['rs485_de','rs485_re_n'] if direction else [])):
        y=40+30*i
        d.text(9,y+13,key,9,INK,True)
        wave(d,72,y,tr[key][left:end],step,18)
    return d


def build(kit,p):
    traces=capture(kit,p)
    pictures={'architecture':architecture(p)}
    for name,trace in traces.items():
        draw=draw_frame if name in ('serial','direction','address','infrared') else draw_capture
        pictures[name]=draw(name,trace)
    for key,drawing in pictures.items():
        (kit/'out/databook'/f'{key}.svg').write_text(drawing.svg())
    return pictures

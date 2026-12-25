"""Create a 1685-2014 component per elaborated top and supported queue depth."""
from pathlib import Path
from xml.etree import ElementTree as ET
import os, subprocess, sys, json, hashlib
def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

ns='http://www.accellera.org/XMLSchema/IPXACT/1685-2014'
ET.register_namespace('ipxact',ns)
extension='urn:openip:uart:1'
ET.register_namespace('uart',extension)
def elem(parent,tag,value=None,**attrs):
    child=ET.SubElement(parent,'{'+ns+'}'+tag,attrs)
    if value is not None:child.text=str(value)
    return child
config=read('profile.json')
bus_width=32
Path('build').mkdir(exist_ok=True)
dest=Path('out/ipxact')
dest.mkdir(exist_ok=True,parents=True)
def publish(root,name):
    ET.indent(root)
    xml=dest/(name+'.xml')
    ET.ElementTree(root).write(xml,encoding='UTF-8',xml_declaration=True)
    if os.getenv('IPXACT_XSD'):
        subprocess.run(['xmllint','--nonet','--noout','--schema',os.environ['IPXACT_XSD'],xml],check=True)
    print('IPXACT',name,sha(xml))
    return ET.parse(xml).getroot()

def identity(name):
    if bus_width!=32:name+=f'_w{bus_width}'
    return dict(vendor='openip.local',library='bus',name=name,version='1.0')

def definition(kind,name):
    root=ET.Element('{'+ns+'}'+kind)
    for k,v in identity(name).items():elem(root,k,v)
    return root

# A local APB4 profile avoids dependencies on an external IP catalog.
signals={'PSTRB':bus_width//8,'PPROT':3,'PCLK':1,'PRESETn':1,'PSEL':1,'PENABLE':1,'PWRITE':1,'PADDR':8,
         'PWDATA':bus_width,'PRDATA':bus_width,'PREADY':1,'PSLVERR':1}
outputs={'PRDATA','PREADY','PSLVERR'}
bus=definition('busDefinition','apb4')
elem(bus,'directConnection','true')
elem(bus,'isAddressable','true')
publish(bus,'apb4')
abstraction=definition('abstractionDefinition','apb4_rtl')
elem(abstraction,'busType',**identity('apb4'))
wires=elem(abstraction,'ports')
for logical,width in signals.items():
    entry=elem(wires,'port')
    elem(entry,'logicalName',logical)
    wire=elem(entry,'wire')
    qualifier={'PCLK':'isClock','PRESETn':'isReset','PADDR':'isAddress',
               'PWDATA':'isData','PRDATA':'isData'}.get(logical)
    if qualifier:elem(elem(wire,'qualifier'),qualifier,'true')
    for mode in ('onMaster','onSlave'):
        side=elem(wire,mode)
        elem(side,'presence','required')
        elem(side,'width',width)
        elem(side,'direction','out' if (logical in outputs)==(mode=='onSlave') else 'in')
publish(abstraction,'apb4_rtl')

def interface(root,top,ports):
    bus=elem(elem(root,'busInterfaces'),'busInterface')
    elem(bus,'name','APB')
    elem(bus,'busType',**identity('apb4'))
    abstraction=elem(elem(bus,'abstractionTypes'),'abstractionType')
    elem(abstraction,'abstractionRef',**identity('apb4_rtl'))
    maps=elem(abstraction,'portMaps')
    for logical,width in signals.items():
        pin=logical.lower()
        if 'clk' in ports and logical in ('PCLK','PRESETn'):pin=pin[1:]
        if len(ports[pin]['bits'])!=width or ports[pin]['direction']!=('output' if logical in outputs else 'input'):
            raise ValueError(f'{top} APB mismatch on {pin}')
        mapping=elem(maps,'portMap')
        elem(elem(mapping,'logicalPort'),'name',logical)
        elem(elem(mapping,'physicalPort'),'name',pin)
    elem(elem(bus,'slave'),'memoryMapRef',memoryMapRef='registers')

alternate={'THR':'DLAB0_WRITE','DLL':'DLAB1','DLM':'DLAB1','FCR':'WRITE'}
clear={'LSR':{'BI','FE','PE','OE'},'MSR':{'DDCD','DRI','DDSR','DCTS'}}
side_effect={'RBR':'DATA','IIR':'ID','RXTAKE':'DR','USR':'BUSY','TXOUT':'DATA','TXCOUNT':'USED','RXCOUNT':'USED'}

def component(top,label,settings):
    files=[p for p in Path('files.f').read_text().splitlines() if not p.startswith('+')]
    params={}
    name=top+'_'+label
    net=Path('build')/(name+'.json')
    overrides=' '.join(f'-chparam {k} {v}' for k,v in params.items())
    script='read_verilog -sv -Irtl '+' '.join(files)+f'; hierarchy -check -top {top} {overrides}; proc; write_json {net}'
    subprocess.run([os.getenv('YOSYS','yosys'),'-q','-p',script],check=True)
    ports=read(net)['modules'][top]['ports']
    root=ET.Element('{'+ns+'}component')
    for key,value in [('vendor','openip.local'),('library','serial'),('name',name),('version',config['version'])]:
        elem(root,key,value)
    interface(root,top,ports)
    mmap=elem(elem(root,'memoryMaps'),'memoryMap')
    elem(mmap,'name','registers')
    block=elem(mmap,'addressBlock')
    for k,v in [('name','uart'),('baseAddress',0),('range',256),('width',bus_width),('usage','register')]:elem(block,k,v)
    primary={}
    aliases={}
    registers=read('spec/registers.json')
    for key,word,access,bank,reset,desc,fields in sorted(registers,key=lambda row:row[0] in alternate):
        if key in alternate:
            if word not in aliases:aliases[word]=elem(primary[word],'alternateRegisters')
            reg=elem(aliases[word],'alternateRegister')
        else:
            if word in primary:raise ValueError('unclassified register alias '+key)
            primary[word]=reg=elem(block,'register')
        elem(reg,'name',key)
        elem(reg,'description',bank+' '+desc)
        if key in alternate:
            elem(elem(reg,'alternateGroups'),'alternateGroup',alternate[key])
        else:
            elem(reg,'addressOffset',word*4)
            elem(reg,'size',8)
        if key in clear or key in side_effect or key in ('TXCOUNT','RXCOUNT','FLAGS','RXDATA','RX9','XSTAT','LINDL','LINDH','LINFR','LINSTAT','LINPID'):
            elem(reg,'volatile','true')
        elem(reg,'access',{'R':'read-only','W':'write-only','RW':'read-write'}[access])
        for f in fields:
            span,field=f.split()
            if field=='RSVD':continue
            idx=list(map(int,span.split(':')))
            lo=idx[-1];width=idx[0]-lo+1
            node=elem(reg,'field')
            elem(node,'name',field)
            elem(node,'bitOffset',lo)
            if reset!='—':
                elem(elem(elem(node,'resets'),'reset'),'value',(int(reset,16)>>lo)&((1<<width)-1))
            elem(node,'bitWidth',width)
            if field=='ARMED':elem(node,'volatile','true')
            if key in ('XSTAT','LINSTAT') and bank!='disabled':
                clearable=field!='ACTIVE' if key=='LINSTAT' else field in ('ERROR','SYNC','BREAK','REJECT')
                elem(node,'access','read-write' if clearable else 'read-only')
                if clearable:elem(node,'modifiedWriteValue','oneToClear')
            if key=='FLAGS':
                elem(node,'access','read-write' if field=='TXLOST' else 'read-only')
                if field=='TXLOST':elem(node,'modifiedWriteValue','oneToClear')
            if bank=='disabled':continue
            if field in clear.get(key,()):elem(node,'readAction','clear')
            elif side_effect.get(key)==field:elem(node,'readAction','modify')
    model=elem(root,'model')
    view=elem(elem(model,'views'),'view')
    elem(view,'name','rtl')
    elem(view,'componentInstantiationRef','hardware')
    inst=elem(elem(model,'instantiations'),'componentInstantiation')
    elem(inst,'name','hardware')
    elem(inst,'language','SystemVerilog')
    elem(inst,'moduleName',top)
    if params:parameters=elem(inst,'moduleParameters')
    for k,v in params.items():
        node=elem(parameters,'moduleParameter',dataType='integer' if k in ('AW','SYNC_STAGES','APB_WIDTH','DMA_RESET') else 'bit')
        elem(node,'name',k);elem(node,'value',v)
    elem(elem(inst,'fileSetRef'),'localName','sources')
    portlist=elem(model,'ports')
    for key,p in ports.items():
        node=elem(portlist,'port')
        elem(node,'name',key)
        wire=elem(node,'wire')
        elem(wire,'direction',{'input':'in','output':'out'}[p['direction']])
        if len(p['bits'])>1:
            vector=elem(elem(wire,'vectors'),'vector')
            elem(vector,'left',len(p['bits'])-1);elem(vector,'right',0)
    fs=elem(elem(root,'fileSets'),'fileSet')
    elem(fs,'name','sources')
    for f in ['rtl/uart_defines.v',*files]:
        entry=elem(fs,'file')
        elem(entry,'name','../../'+f)
        elem(entry,'fileType','systemVerilogSource')
        if f.endswith('defines.v'):elem(entry,'isIncludeFile','true')
    # Dynamic selection and serial-domain signals have no generic
    # conditional selector in this component's 1685-2014 address map.
    ext=elem(root,'vendorExtensions')
    for reg,dlab,action in [('RBR',0,'read'),('THR',0,'write'),('DLL',1,'read-write'),
                            ('IER',0,'read-write'),('DLM',1,'read-write'),('FRAC',1,'write'),
                            ('RXTAKE',0,'read'),('IIR',0,'read'),('FCR',0,'write')]:
        if reg=='FRAC' and not settings['fractional']:continue
        attrs=dict(register=reg,access=action)
        if reg not in ('IIR','FCR'):attrs['LCR_DLAB']=str(dlab)
        ET.SubElement(ext,'{'+extension+'}select',attrs)
    serial=settings['clock']=='dual'
    ET.SubElement(ext,'{'+extension+'}serialDomain',
                  clock='sclk' if serial else 'clk',reset='sresetn' if serial else 'resetn',
                  irqClock='pclk' if serial else 'clk',resetPolarity='activeLow',
                  dmaEnabled=str(settings['dma']).lower(),dmaReset=settings['dma_reset'],
                  dmaActiveLow=str(settings['dma_active_low']).lower(),syncStages=str(settings['sync_stages']),
                  idlePorts='tx_idle rx_idle',dmaPorts=' '.join(k for k in ports if k.startswith('dma_')))
    doc=publish(root,name)
    assert len(doc.findall('.//{*}port'))==len(ports)
    assert len(doc.findall('.//{*}portMap'))==len(signals)
    bank={}
    for reg in doc.findall('.//{*}register'):
        offset=int(reg.findtext('{*}addressOffset'))
        for r in [reg,*reg.findall('.//{*}alternateRegister')]:
            bank[r.findtext('{*}name')]=offset
    assert bank=={row[0]:4*row[1] for row in registers}

component('uart_platform',config['name'],config['config'])

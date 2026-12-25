"""Generate register constants consumed by software and testbenches."""
from pathlib import Path
import json,sys
spec=json.loads(Path("spec/registers.json").read_text())
def constants():
    for name,word,access,bank,reset,desc,fields in spec:
        yield name,4*word
        bits=0
        for field in fields:
            pos,label=field.split()
            bounds=list(map(int,pos.split(':')))
            hi,lo=bounds[0],bounds[-1]
            assert 7>=hi>=lo>=0
            mask=((2<<hi)-1)^((1<<lo)-1)
            assert not bits&mask
            bits|=mask
            if label!='RSVD':
                yield name+'_'+label+'_SHIFT',lo
                yield name+'_'+label+'_MASK',mask
        assert bits==255
        if reset!='—':yield name+'_RESET',int(reset,16)
def emit(path,header,line,footer):
    body=header+''.join(line.format(k,v)+'\n' for k,v in constants())+footer
    if '--check' in sys.argv:
        if Path(path).read_text()!=body:sys.exit(path+' is stale. Run make regen')
    else:Path(path).write_text(body)
emit('sw/include/uart_regs.h','/* Generated from spec/registers.json */\n#ifndef OPENIP_UART_REGS_H\n#define OPENIP_UART_REGS_H\n','#define UART_{} 0x{:02x}u','#endif\n')
emit('sim/uart_regs.svh','// Generated from spec/registers.json\n', "localparam logic [7:0] UART_{} = 8'h{:02x};",'')

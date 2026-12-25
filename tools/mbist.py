"""Bind a banked queue to a March C- test controller."""
from pathlib import Path
import shutil

HERE=Path(__file__).resolve().parents[1]/"rtl/mbist"


def change(p,old,new):
    t=p.read_text()
    assert t.count(old)==1,(p,old)
    p.write_text(t.replace(old,new))


def integrate(b,n):
    rtl=b/'rtl'
    banks=n//256
    last=banks-1
    half=banks//2
    bus='input wire [13:0] march, output wire [%d:0] mismatch,\n    '
    top=rtl/'uart_platform.sv'
    change(top,'    input wire pclk,',f'''    input wire mbist_mode,mbist_start,
    output wire mbist_active,mbist_done,mbist_busy,
    output wire [{last}:0] mbist_failed,
    output wire [8:0] mbist_row, output wire [2:0] mbist_step,
    input wire pclk,''')
    ctrl=(HERE/'controller.svh').read_text().replace('@COUNT@',str(banks)).replace('@LAST@',str(last))
    change(top,'    uart_selected serial(',ctrl+'    uart_selected serial(')
    change(top,'.resetn(sn),.psel(phase!=IDLE)', '.resetn(sn && !mbist_active),.psel(phase!=IDLE && !mbist_active)')
    change(top,'ACCESS: if(ready)','ACCESS: if(ready || mbist_active)')
    change(top,'response<={fault,data[7:0]}','response<=mbist_active ? 9\'h100 : {fault,data[7:0]}')
    p=rtl/'uart_selected.sv'
    change(p,'module uart_selected (','module uart_selected (\n    '+bus%last)
    change(p,'.clk(core_clk),.psel,','.march,.mismatch,.clk(core_clk),.psel,')
    p=rtl/'uart_ip.sv'
    change(p,'input wire ref_clk',bus%last+'input wire ref_clk')
    for k,unit in enumerate(('transmitter','receiver')):
        tag=('tx','rx')[k]
        opening=tag+'_engine (\n        '
        change(p,opening+'clk,',opening+f'march,mismatch[{k*half} +: {half}],clk,')
        f=rtl/('uart_'+unit+'.v')
        change(f,'(clk, wb_rst_i, lcr,','(march, mismatch, clk, wb_rst_i, lcr,')
        point='input nine,' if k==0 else 'input lin,suppress;'
        change(f,point,f'input [13:0] march;\noutput [{half-1}:0] mismatch;\n'+point)
        change(f,'fifo_'+tag+' (','fifo_'+tag+' (\n    .march,.mismatch,')
    change(rtl/'uart_queue.sv','input wire clk, rst,',bus%(half-1)+'input wire clk, rst,')
    change(rtl/'banked.sv','input wire clk,we,',bus%(half-1)+'input wire clk,we,')
    change(rtl/'banked.sv','            .clk,.en(', '            .march,.mismatch(mismatch[k]),.clk,.en(')
    shutil.copyfile(HERE/'port.sv',rtl/'ram.sv')
    shutil.copyfile(HERE/'uart_mbist.sv',rtl/'uart_mbist.sv')
    for name in ('sim.f','files.f','synth.ys'):
        change(b/name,'rtl/uart_platform.sv','rtl/uart_mbist.sv'+(' ' if name=='synth.ys' else '\n')+'rtl/uart_platform.sv')
    tb=b/'sim/test.sv'
    change(tb,'    uart_platform dut', (HERE/'sequence.svh').read_text()+'    uart_platform dut')
    change(tb,'    initial begin\n        cycles(6);resetn=1;', '''    initial begin
        if($test$plusargs("mbist"))exercise();
        cycles(6);resetn=1;''')
    change(tb,'resetn=0,psel','resetn=1,psel')
    change(tb,'pclk=0,presetn=0;','pclk=0,presetn=1;\n    initial #1 begin resetn=0;presetn=0;end')
    change(b/'Makefile','+half=7 +store\n','+half=7 +mbist +store\n')
    change(b/'platform.sdc','set_case_analysis 0 [get_ports test_en]',
           'set_case_analysis 0 [get_ports {test_en mbist_mode mbist_start}]')

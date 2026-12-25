"""Refresh the static Pages directory or compare it to completed kit builds."""
from pathlib import Path
import argparse
import sys

IP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(IP))
import configure

PAGES = IP/'docs'
PRESETS = {
    'basic': ('Standard UART', '基础串口', '128 × 2', 'Register FIFOs · 寄存器队列'),
    'full': ('Protocol options', '协议扩展', '128 × 2', 'RS-485 · 9-bit · SIR · LIN'),
    'full_march2048': ('Memory interface', '存储器接口', '2048 × 2', 'Synchronous SRAM · MBIST'),
}


def index():
    version = configure.read(IP/'spec/platform.json')['version']
    result = ['''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenIP UART • Databooks</title>
<style>
body{margin:0;color:#272421;background:#f7f5f3;font:16px/1.6 system-ui,sans-serif}
main{max-width:1100px;margin:auto;padding:4vw}section{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:18px}
header{background:white;border-bottom:3px solid #ff710d;padding:4%;margin-bottom:24px}
b,code{color:#a63d00}h1{font-size:clamp(27px,4vw,45px);line-height:1.2;margin:.35em 0}
article{background:white;padding:1.5em;border-top:3px solid #ff710d}
h2{font-size:22px;margin:.7em 0}small{color:#615b56}a{color:#a63d00;text-underline-offset:3px}
a:hover,a:focus{background:#fff0e5}footer{margin-top:2em}header small{color:#a63d00}
</style><main>''',
        f'<header><img width="52" src="assets/ecos_logo_color.svg" alt="eCOS"><h1>OpenIP UART {version}</h1>',
        'Databooks · 串口使用手册</header>',
        '<p>Start with <b>basic</b>. Match the manual to your profile before writing registers.<br>',
        '首次使用请选择基础版。编程前请核对实例名称与功能掩码。</p><section>']
    for name, (title, zh, capacity, features) in PRESETS.items():
        result.append(f'<article><code>{name}</code><h2>{title}<br>{zh}</h2>{capacity} &nbsp; FIFO<br><small>{features}</small>')
        for lang, suffix in [('English',''),('简体中文','.zh-CN')]:
            links = [f'<a href="{name}/Databook{suffix}.{ext}">{label}</a>'
                     for ext,label in [('html','HTML'),('pdf','PDF'),('md','Markdown')]]
            result.append(f'<p><b>{lang}</b><br>'+' &nbsp; '.join(links)+'</p>')
        result.append('</article>')
    result.append('''</section><footer>Generate the exact manual with <code>make docs PROFILE=…</code>.<br>
其他配置请使用生成命令取得对应手册。<br>
<small>© OpenIP contributors · <a href="LICENSE.txt">Apache 2.0</a> · <a href="NOTICE.txt">Notices</a> · <a href="FONT-LICENSE.txt">Font license</a></small></footer></main></html>''')
    return ('\n'.join(result)+'\n').encode()


def publish(check=False):
    files = {'index.html':index(), '.nojekyll':b'', 'LICENSE.txt':(IP/'LICENSE').read_bytes(),
             'NOTICE.txt':(IP/'NOTICE').read_bytes()}
    for name in PRESETS:
        if not check:
            configure.generate(name, configure.resolve(configure.PROFILES[name]), docs=True)
        directory=configure.OUT/name/'out/databook'
        # One copy of each shared plot on Pages. Downloadable kits stand alone.
        links={}
        for f in sorted(directory.glob('*.svg')):
            dest='assets/'+f.name
            if f.stem=='architecture':
                dest=f"assets/architecture-{configure.PROFILES[name]['depth']}.svg"
            content=f.read_bytes()
            if files.setdefault(dest,content)!=content:
                raise ValueError(f'Conflicting plot for {dest}')
            links[f.name]='../'+dest
        files[name+'/timing.json']=(directory/'timing.json').read_bytes()
        for suffix in ('','.zh-CN'):
            for ext in ('pdf','html','md'):
                f=f'Databook{suffix}.{ext}'
                data=(directory/f).read_bytes()
                if ext!='pdf':
                    for src,dest in links.items():
                        data=data.replace(src.encode(),dest.encode())
                files[name+'/'+f]=data
    for name, data in files.items():
        dest = PAGES/name
        if check:
            if dest.read_bytes()!=data:
                raise RuntimeError('Stale Pages copy. Run make site for '+name)
        else:
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(data)
    expected = set(files)|{'FONT-LICENSE.txt'}
    paths = {str(f.relative_to(PAGES)) for f in PAGES.rglob('*') if f.is_file()}
    if paths!=expected:
        raise RuntimeError(f'Unexpected Pages inventory {paths ^ expected}')
    print('PAGES_OK',len(paths))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    publish(parser.parse_args().check)

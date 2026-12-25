"""Use the supplied eCOS artwork as a reusable PDF vector form and a web asset."""
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from reportlab.graphics.svgpath import SvgPath
from reportlab.lib.colors import HexColor

LOGO = Path(__file__).resolve().parents[1]/'docs/assets/ecos_logo_color.svg'
INK = '#272421'
MUTED = '#615B56'
ORANGE = '#FF710D'
RUST = '#A63D00'
PALE = '#FFF0E5'
RULE = '#E6DBD2'
PAPER = '#FCFAF8'


def logo_form(doc):
    """Read the logo's SVG primitives directly. Reject unsupported artwork changes."""
    root = ET.parse(LOGO).getroot()
    x,y,w,h = map(float,root.attrib['viewBox'].split())

    def render(node):
        kind = node.tag.split('}')[-1]
        style = dict(item.split(':',1) for item in node.get('style','').split(';') if item)
        doc.saveState()
        if 'transform' in node.attrib:
            move = re.fullmatch(r'translate\(([-.\d]+),([-.\d]+)\)',node.get('transform'))
            if not move:
                raise ValueError(node.get('transform'))
            doc.translate(*map(float,move.groups()))
        if kind in ('svg','g'):
            for child in node:
                render(child)
        elif kind in ('rect','circle'):
            doc.setFillColor(HexColor(style['fill']))
            if kind=='rect':
                doc.rect(*(float(node.get(k)) for k in ('x','y','width','height')),stroke=0,fill=1)
            else:
                if style['fill'].upper()!=ORANGE:
                    raise ValueError('Update the palette for this logo')
                doc.circle(*(float(node.get(k)) for k in ('cx','cy','r')),stroke=0,fill=1)
        elif kind=='path':
            path = SvgPath(node.get('d'))
            if path.operators != [0]+[1]*(len(path.points)//2-1):
                raise ValueError('Expected a single open polyline')
            doc.setStrokeColor(HexColor(style['stroke']))
            doc.setLineWidth(float(style['stroke-width']))
            doc.setLineCap(2)
            doc.setLineJoin(1)
            outline = doc.beginPath()
            outline.moveTo(*path.points[:2])
            for i in range(2,len(path.points),2):
                outline.lineTo(*path.points[i:i+2])
            doc.drawPath(outline)
        elif kind!='defs' or len(node):
            raise ValueError(kind)
        doc.restoreState()

    doc.beginForm('TeamLogo',0,0,1,1)
    doc.transform(1/w,0,0,-1/h,-x/w,1+y/h)
    render(root)
    doc.endForm()

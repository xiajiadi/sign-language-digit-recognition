from pathlib import Path
import re
import sys
import subprocess
import tempfile
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from PIL import Image, ImageOps

ROOT=Path(__file__).resolve().parent
source_images=ROOT.parent.parent/'standards'
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)==2 else Path.cwd()/'report-output'
OUT.mkdir(parents=True,exist_ok=True)
temp=tempfile.TemporaryDirectory(prefix='render-signlang-v31-')
FIG=Path(temp.name)
STEM='software-design-report-v3.1'
d=Document()
sec=d.sections[0]
sec.page_width=Cm(21); sec.page_height=Cm(29.7)
sec.top_margin=Cm(2.24);sec.bottom_margin=Cm(2.05);sec.left_margin=Cm(2.35);sec.right_margin=Cm(2.35)
sec.footer_distance=Cm(0.95)
sec.different_first_page_header_footer=True

def node(name, attrs=None):
    p=OxmlElement('w:'+name)
    for k,v in (attrs or {}).items():p.set(qn('w:'+k),str(v))
    return p
def set_font(style, size, east='Noto Serif CJK SC', latin='Times New Roman', bold=False):
    style.font.name=latin
    style.font.size=Pt(size)
    style.font.bold=bold
    style.font.color.rgb=RGBColor(20,20,20)
    rp=style.element.get_or_add_rPr()
    rp.rFonts.set(qn('w:eastAsia'),east)
    for k in ('asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme'):
        rp.rFonts.attrib.pop(qn('w:'+k),None)
def style(name,size,east='Noto Serif CJK SC',before=0,after=5,line=17,bold=False,indent=0):
    ss=d.styles[name] if name in d.styles else d.styles.add_style(name,WD_STYLE_TYPE.PARAGRAPH)
    set_font(ss,size,east,bold=bold)
    p=ss.paragraph_format
    p.space_before=Pt(before);p.space_after=Pt(after)
    p.line_spacing=Pt(line);p.first_line_indent=Pt(indent)
    p.widow_control=True
    return ss
style('Normal',11.5,after=6,line=18.2,indent=23)
for n,size,before,after in [(1,20,0,17),(2,15,0,11),(3,11.5,8,5)]:
    s=style(f'Heading {n}',size,'Noto Sans CJK SC',before,after,size+8,True)
    s.paragraph_format.keep_with_next=True
style('Body Note',9.3,after=6,line=15)
style('Caption',10,'Noto Sans CJK SC',before=3,after=8,line=15)
style('Table Title',10,'Noto Sans CJK SC',before=6,after=5,line=15,bold=True).paragraph_format.keep_with_next=True
style('Table Cell',10,after=0,line=15.5)
style('Matrix Cell',8.5,after=0,line=12.5)
style('Reference Entry',10,after=5,line=15)
style('TOC Entry',10,after=2.0,line=16.5)
style('Code Block',8.9,'Noto Sans CJK SC',after=2,line=13)
style('Cover Meta',12,'Noto Sans CJK SC',before=0,after=7,line=19)
style('Cover Title',25,'Noto Sans CJK SC',before=0,after=7,line=41,bold=True)
style('Cover Subtitle',19,'Noto Sans CJK SC',before=19,after=25,line=28)
style('Footer',9,after=0,line=13)
foot=sec.footer.paragraphs[0]
foot.alignment=WD_ALIGN_PARAGRAPH.CENTER
page_field=node('fldSimple',{'instr':'PAGE'})
fallback=node('r'); t=node('t');t.text='1';fallback.append(t);page_field.append(fallback); foot._p.append(page_field)
core=d.core_properties
core.title='面向特殊教育数概念入门的国家通用数字手语识别与交互学习系统'
core.subject='软件工程设计报告 v3.1 候选基线'
core.author='课程项目组'
core.keywords='国家通用手语, 数概念, 数据流图, 实体关系图, 状态机'

def hyperlink(p,label,target,internal=False):
    tag=node('hyperlink',{'anchor':target}) if internal else OxmlElement('w:hyperlink')
    if not internal:tag.set(qn('r:id'),p.part.relate_to(target,RT.HYPERLINK,is_external=True))
    run=node('r');props=node('rPr');props.append(node('color',{'val':'202020'}))
    if not internal:props.append(node('u',{'val':'single'}))
    txt=node('t');txt.set(qn('xml:space'),'preserve');txt.text=label
    run.append(props);run.append(txt);tag.append(run);p._p.append(tag)
def rich(p,txt):
    for k,part in enumerate(re.split(r'\*\*(.+?)\*\*',txt)):
        if part:
            r=p.add_run(part)
            if k%2:r.bold=True
    return p

def title(txt,kind='Heading 2'):
    return d.add_paragraph(txt,style=kind)

def caption(txt,table=False):
    p=d.add_paragraph(txt,style='Table Title' if table else 'Caption')
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    return p

def table(rows,widths=None,matrix=False):
    total=16.3
    n=len(rows[0])
    if not widths:widths=[1]*n
    assert len(widths)==n
    assert all(len(r)==n for r in rows),rows
    tb=d.add_table(rows=0, cols=n)
    tb.alignment=WD_TABLE_ALIGNMENT.CENTER;tb.autofit=False
    for col,w in zip(tb.columns,widths):col.width=Cm(total*w/sum(widths))
    borders=node('tblBorders')
    for name in ('top','left','bottom','right','insideH','insideV'):
        borders.append(node(name,{'val':'single','sz':5,'color':'AAAAAA'}))
    tb._tbl.tblPr.append(borders)
    mar=node('tblCellMar')
    for direction,z in [('top',76),('bottom',76),('left',105),('right',105)]:
        mar.append(node(direction,{'w':z if not matrix else 44,'type':'dxa'}))
    tb._tbl.tblPr.append(mar)
    for i,row in enumerate(rows):
        rr=tb.add_row()
        tr=rr._tr.get_or_add_trPr(); tr.append(node('cantSplit'))
        if i==0:tr.append(node('tblHeader'))
        for j,txt in enumerate(row):
            c=rr.cells[j];c.width=Cm(total*widths[j]/sum(widths))
            c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER if matrix else WD_CELL_VERTICAL_ALIGNMENT.TOP
            if i==0 or matrix and j==0:
                c._tc.get_or_add_tcPr().append(node('shd',{'fill':'EFEFEF','val':'clear'}))
            p=c.paragraphs[0];p.style='Matrix Cell' if matrix else 'Table Cell'
            if matrix or i==0:p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            if i==0:p.paragraph_format.keep_with_next=True
            rich(p,txt.replace(' /n ','\n'))
            if i==0:
                for rn in p.runs:rn.bold=True

def figure(name, width, cap, alt):
    p=d.add_paragraph(style='Body Note')
    p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next=True
    p.paragraph_format.space_before=Pt(5)
    p.paragraph_format.space_after=Pt(0)
    p.paragraph_format.line_spacing=1.0
    inline=p.add_run().add_picture(str(FIG/(name+'.png')),width=Cm(float(width)))
    inline._inline.docPr.set('descr',alt)
    caption(cap)

def matrix():
    caption('表5-5　静态封闭集的 11 × 11 混淆矩阵记录表（计数）',True)
    labels=[str(i) for i in range(11)]
    table([['真实↓ / 预测→']+labels]+[[x]+['—']*11 for x in labels],[2.05]+[1]*11,matrix=True)

def cover():
    for _ in range(5): d.add_paragraph(style='Cover Meta')
    for v in ('面向特殊教育数概念入门的','国家通用数字手语识别','与交互学习系统'):
        p=d.add_paragraph(v,style='Cover Title');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    p=d.add_paragraph('软件工程设计报告',style='Cover Subtitle');p.alignment=WD_ALIGN_PARAGRAPH.CENTER
    for v in ('版本 v3.1（候选）', '在 v3.0 正式定稿基础上修订', '2026 年 12 月 3 日'):
        p=d.add_paragraph(v,style='Cover Meta');p.alignment=WD_ALIGN_PARAGRAPH.CENTER

for source in sorted((ROOT/'figures').glob('*.svg')):
    subprocess.run(['inkscape',str(source),'--export-width=2260',f'--export-filename={FIG/source.with_suffix(".png").name}'],
                   check=True, capture_output=True)
for source,dest in [('数字手语标准_0-5.png','4-1'),('数字手语标准_6-10.png','4-2')]:
    image=Image.open(source_images/source).convert('RGB')
    ImageOps.grayscale(image).save(FIG/(dest+'.png'),optimize=True)
data=(ROOT/'report-source.txt').read_text(encoding='utf-8')
chunks=re.split(r'^@page ',data,flags=re.M)[1:]
refs={}
seen={}
for ref_line in data.splitlines():
    if m:=re.match(r'@ref \[(\d+)\] (.+)',ref_line):
        refs[int(m[1])]=m[2]
def map_citation(m):
    old=[]
    for group in m[1].split(','):
        ends=list(map(int,group.split('–')))
        old.extend(range(ends[0],ends[-1]+1))
    nums=sorted({seen.setdefault(o,len(seen)+1) for o in old})
    groups=[]
    for n in nums:
        if groups and groups[-1][-1]+1==n:
            groups[-1].append(n)
        else:
            groups.append([n])
    return '['+','.join(str(g[0]) if len(g)==1 else f'{g[0]}–{g[-1]}' for g in groups)+']'
normalized=[]
for c in chunks:
    if not c.startswith('T|参考文献'):
        c=re.sub(r'\[([\d,–]+)\]',map_citation,c)
    normalized.append(c)
assert set(seen)==set(refs),(set(seen),set(refs))
ordered=[f'@ref [{new}] {refs[old]}' for old,new in seen.items()]
for idx,c in enumerate(normalized):
    if c.startswith('T|参考文献'):
        remainder='\n### '+c.split('\n### ',1)[1] if '\n### ' in c else ''
        part='一二三'.index(c.split('（',1)[1][0]); seq=ordered[part*12:(part+1)*12]
        normalized[idx]=c.splitlines()[0]+'\n'+'\n'.join(seq)+remainder+'\n'
chunks=normalized
toc=[]
for ix,c in enumerate(chunks):
    header=c.splitlines()[0]
    kind,name=header.split('|',1)
    if kind in {'H','S','T'}:toc.append((ix+2,kind,name,f'page{ix+2}'))
cover()
for ix,c in enumerate(chunks):
    n=ix+2
    header,*rows=c.strip().splitlines()
    kind,name=header.split('|',1)
    style_name='Heading 1' if kind in {'H','T','N'} else 'Heading 2'
    p=title(name,style_name);p.paragraph_format.page_break_before=True
    if kind=='N':
        pr=p._p.get_or_add_pPr();pr.append(node('outlineLvl',{'val':'9'}))
    p._p.append(node('bookmarkStart',{'id':n,'name':f'page{n}'}))
    p._p.append(node('bookmarkEnd',{'id':n}))
    i=0
    while i<len(rows):
        line=rows[i].strip();i+=1
        if not line:continue
        if line in ('@toc1','@toc2'):
            for page,cat,entry,tag in (toc[:24] if line=='@toc1' else toc[24:]):
                p=d.add_paragraph(style='TOC Entry')
                p.paragraph_format.left_indent=Cm(0.56 if cat=='S' else 0)
                p.paragraph_format.tab_stops.add_tab_stop(Cm(16.3 if cat!='S' else 15.74), WD_TAB_ALIGNMENT.RIGHT,WD_TAB_LEADER.DOTS)
                hyperlink(p,entry,tag,True);p.add_run('\t'+str(page))
            continue
        if line=='@matrix':matrix();continue
        if line.startswith('@table '):
            raw=line[7:].split('|')
            caption(raw[0],True)
            nums=list(map(float,raw[1].split(','))) if len(raw)>1 else None
            rr=[]
            while i<len(rows) and rows[i].startswith('|'):
                rr.append([x.strip() for x in rows[i].strip().strip('|').split('|')]);i+=1
            table(rr,nums);continue
        if line.startswith('@img '):
            figure(*line[5:].split('|'));continue
        if line.startswith('@ref '):
            label,*url=line[5:].split('|')
            p=d.add_paragraph(label,style='Reference Entry')
            for j,link in enumerate(url):
                p.add_run('　')
                hyperlink(p,'在线来源' if j==0 else '补充来源',link)
            continue
        if line.startswith('### '):
            title(line[4:],'Heading 3');continue
        if line.startswith('! '):
            p=d.add_paragraph(style='Body Note');rich(p,line[2:]);continue
        if line.startswith('> '):
            p=d.add_paragraph(style='Code Block');p.add_run(line[2:]);continue
        rich(d.add_paragraph(),line)

d.save(OUT/(STEM+'.docx'))
print(f'Expected {len(chunks)+1} pages')
temp.cleanup()

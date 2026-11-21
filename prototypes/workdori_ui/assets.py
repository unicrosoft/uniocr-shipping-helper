"""Bundled fonts and SVGs only. No runtime downloads or system installation."""
from pathlib import Path
from functools import lru_cache
import xml.etree.ElementTree as ET
from PySide6.QtCore import QResource,QFile,QByteArray,QRectF,Qt
from PySide6.QtGui import QFont,QFontDatabase,QIconEngine,QIcon,QPixmap,QPainter
from PySide6.QtSvg import QSvgRenderer

HERE=Path(__file__).resolve().parent
PREFIX=':/workdori-v12/'
FONT_IDS=[]
NAV={'홈':'house','출고':'truck','문서 인식':'scan-line','파레트':'package','마감·정산':'receipt-text','일정·업무':'calendar-days','기준정보':'database','설정':'settings'}

def read_resource(path):
    f=QFile(PREFIX+path)
    if not f.open(QFile.OpenModeFlag.ReadOnly):raise RuntimeError('시제품 표시 자료를 열지 못했습니다: '+path)
    data=bytes(f.readAll());f.close();return data

def load_fonts():
    if FONT_IDS:return tuple(FONT_IDS)
    if not QResource.registerResource(str(HERE/'resources/design-system.rcc')):
        raise RuntimeError('시제품 글꼴·아이콘 자료를 열지 못했습니다. assets 폴더를 함께 보관해 주세요.')
    for name in ('Regular','SemiBold','Bold'):
        fid=QFontDatabase.addApplicationFont(PREFIX+'fonts/Pretendard-'+name+'.ttf')
        if fid<0 or 'Pretendard' not in QFontDatabase.applicationFontFamilies(fid):
            raise RuntimeError('시제품의 Pretendard 글꼴을 불러오지 못했습니다.')
        FONT_IDS.append(fid)
    return tuple(FONT_IDS)

def tabular(font):
    f=QFont(font);f.setFeature(QFont.Tag('tnum'),1);return f

@lru_cache(maxsize=96)
def svg_bytes(name,color,stroke=2):
    data=read_resource('lucide/'+name+'.svg')
    root=ET.fromstring(data)
    allowed={'svg','path','circle','line','polyline','polygon','rect','ellipse','g'}
    for node in root.iter():
        if node.tag.split('}')[-1] not in allowed:raise ValueError('Unsupported SVG content')
        if any(k.lower().startswith('on') or k.endswith('href') for k in node.attrib):raise ValueError('External SVG references are not allowed')
    return data.replace(b'stroke="currentColor"',f'stroke="{color}"'.encode()).replace(b'stroke-width="2"',f'stroke-width="{stroke}"'.encode())

class SvgEngine(QIconEngine):
    def __init__(self,name,color,disabled,stroke=2):
        super().__init__();self.name=name;self.color=color;self.disabled=disabled;self.stroke=stroke
    def clone(self):return SvgEngine(self.name,self.color,self.disabled,self.stroke)
    def paint(self,painter,rect,mode,state):
        data=svg_bytes(self.name,self.disabled if mode==QIcon.Mode.Disabled else self.color,self.stroke)
        renderer=QSvgRenderer(QByteArray(data));renderer.render(painter,QRectF(rect))
    def pixmap(self,size,mode,state):
        pix=QPixmap(size);pix.fill(Qt.GlobalColor.transparent);painter=QPainter(pix)
        self.paint(painter,pix.rect(),mode,state);painter.end();return pix

@lru_cache(maxsize=160)
def icon(name,color='#182230',stroke=2):return QIcon(SvgEngine(name,color,'#475467',stroke))

def action_icon(caption):
    if caption=='?' or caption=='도움말':return 'circle-help'
    if '삭제' in caption:return 'trash-2'
    if '저장' in caption:return 'save'
    if caption=='취소':return 'x'
    if '수정' in caption:return 'pencil'
    if '이력' in caption:return 'history'
    if '이전' in caption:return 'chevron-left'
    if '다음' in caption:return 'chevron-right'
    if '복귀' in caption:return 'arrow-left'
    if '오늘'==caption or '이번 달'==caption:return 'calendar-days'
    if '등록' in caption or '추가' in caption or '＋ 일정' in caption:return 'plus'
    if '조회' in caption or '검색' in caption:return 'search'
    if '검수' in caption:return 'clipboard-check'
    if '스캔' in caption:return 'scan-line'
    if '완료' in caption:return 'circle-check'
    if '조정' in caption:return 'list-filter'
    return None

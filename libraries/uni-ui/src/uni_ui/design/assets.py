"""Approved bundled fonts/SVGs. No download, system install or app font changes."""
from pathlib import Path
from functools import lru_cache
import json,re,xml.etree.ElementTree as ET
from PySide6.QtCore import QResource,QFile,QByteArray,QRectF,Qt
from PySide6.QtGui import QGuiApplication,QFont,QFontDatabase,QIconEngine,QIcon,QPixmap,QPainter
from PySide6.QtSvg import QSvgRenderer

HERE=Path(__file__).resolve().parent
PREFIX=':/uni-ui/high-visibility-v1/workdori-v12/'
_ROOT='/uni-ui/high-visibility-v1';_registered=False;_font_ids=()

def asset_manifest():
    return json.loads((HERE/'resources/manifest.json').read_text(encoding='utf-8'))

def _register():
    global _registered
    if not _registered:
        if not QResource.registerResource(str(HERE/'resources/design-system.rcc'),_ROOT):
            raise RuntimeError('공통 화면의 글꼴·아이콘 자료를 열지 못했습니다.')
        _registered=True

def read_resource(path):
    if path not in asset_manifest()['files'] or '..' in path.split('/'):
        raise ValueError('Unknown bundled design resource')
    _register();file=QFile(PREFIX+path)
    if not file.open(QFile.OpenModeFlag.ReadOnly):raise RuntimeError('공통 화면의 표시 자료를 열지 못했습니다.')
    try:return bytes(file.readAll())
    finally:file.close()

def load_fonts():
    global _font_ids
    if _font_ids:return _font_ids
    if QGuiApplication.instance() is None:raise RuntimeError('Create the Qt application before loading fonts')
    _register();ids=[]
    try:
        for weight in ('Regular','SemiBold','Bold'):
            fid=QFontDatabase.addApplicationFont(PREFIX+'fonts/Pretendard-'+weight+'.ttf')
            if fid<0:raise RuntimeError('공통 화면의 Pretendard 글꼴을 불러오지 못했습니다.')
            ids.append(fid)
            if 'Pretendard' not in QFontDatabase.applicationFontFamilies(fid):raise RuntimeError('Unexpected bundled font')
    except Exception:
        for fid in ids:QFontDatabase.removeApplicationFont(fid)
        raise
    _font_ids=tuple(ids);return _font_ids

def tabular(font):
    result=QFont(font);result.setFeature(QFont.Tag('tnum'),1);return result

def design_font(size=18,weight=QFont.Weight.Normal):
    load_fonts();result=QFont('Pretendard');result.setPixelSize(size);result.setWeight(weight);return tabular(result)

def _validate(name,color,stroke):
    if not isinstance(name,str) or not re.fullmatch(r'[a-z0-9-]+',name) or 'lucide/'+name+'.svg' not in asset_manifest()['files']:
        raise ValueError('Unknown bundled icon')
    if not isinstance(color,str) or not re.fullmatch(r'#[0-9a-fA-F]{6}',color):raise ValueError('Invalid icon color')
    if type(stroke) not in (int,float) or stroke not in (2,2.5):raise ValueError('Unsupported icon stroke')

@lru_cache(maxsize=128)
def svg_bytes(name,color,stroke=2):
    _validate(name,color,stroke);data=read_resource('lucide/'+name+'.svg');root=ET.fromstring(data)
    allowed={'svg','path','circle','line','polyline','polygon','rect','ellipse','g'}
    for node in root.iter():
        if node.tag.split('}')[-1] not in allowed or any(k.lower().startswith('on') or k.endswith('href') for k in node.attrib):
            raise ValueError('Unsupported SVG content')
    return data.replace(b'stroke="currentColor"',f'stroke="{color}"'.encode()).replace(b'stroke-width="2"',f'stroke-width="{stroke}"'.encode())

class SvgEngine(QIconEngine):
    def __init__(self,name,color,stroke=2):super().__init__();self.name=name;self.color=color;self.stroke=stroke
    def clone(self):return SvgEngine(self.name,self.color,self.stroke)
    def paint(self,painter,rect,mode,state):
        color='#475467' if mode==QIcon.Mode.Disabled else self.color
        QSvgRenderer(QByteArray(svg_bytes(self.name,color,self.stroke))).render(painter,QRectF(rect))
    def pixmap(self,size,mode,state):
        result=QPixmap(size);result.fill(Qt.GlobalColor.transparent);painter=QPainter(result)
        try:self.paint(painter,result.rect(),mode,state)
        finally:painter.end()
        return result

@lru_cache(maxsize=160)
def icon(name,color='#182230',stroke=2):
    _validate(name,color,stroke);return QIcon(SvgEngine(name,color,stroke))

def action_icon(caption):
    """Visual mapping only; never rename a caption or connect a business action."""
    if caption=='?' or caption=='도움말':return 'circle-help'
    for word,glyph in (('삭제','trash-2'),('저장','save'),('수정','pencil'),('이력','history'),('이전','chevron-left'),('다음','chevron-right'),('등록','plus'),('추가','plus'),('조회','search'),('검색','search'),('검수','clipboard-check'),('완료','circle-check')):
        if word in caption:return glyph
    return 'x' if caption=='취소' else None

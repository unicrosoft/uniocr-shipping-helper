"""Actual Qt-rendered font and icon reference boards, synthetic text only."""
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication,QWidget,QVBoxLayout,QGridLayout,QLabel,QHBoxLayout
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt,QSize
from PySide6.QtTest import QTest
from app import load_fonts,stylesheet,tabular,icon,C
OUT=Path(__file__).resolve().parents[2]/'output/design/workdori-readable-light-v12-20261119/after'
app=QApplication([]);load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(tabular(font))
def text(value,size=18,weight=400):
    w=QLabel(value);w.setTextFormat(Qt.TextFormat.PlainText);w.setWordWrap(True)
    f=QFont('Pretendard');f.setPixelSize(size);f.setWeight(QFont.Weight(weight));w.setFont(tabular(f));return w
def board(width,height):
    w=QWidget();w.setObjectName('surface');w.setStyleSheet('QWidget#surface {background:#F8FAFC;} QLabel {color:#182230;}')
    w.setFixedSize(width,height);v=QVBoxLayout(w);v.setContentsMargins(32,24,32,24);v.setSpacing(16);return w,v
def capture(w,name):
    w.show();app.processEvents();QTest.qWait(40);w.grab().save(str(OUT/name));w.close()
w,v=board(1600,520)
v.addWidget(text('Pretendard 1.3.9 · 설치 없이 내장 자료에서 표시',28,700))
for weight,size,name in ((400,18,'Regular'),(600,18,'Semibold'),(700,28,'Bold')):
    v.addWidget(text(f'{name} {weight} / {size}px   한글·English·숫자  2026.11.19 · 12,345박스',size,weight))
v.addWidget(text('보조 설명 16px · 긴 거래처명과 원래 값은 툴팁·상세에서 확인합니다.',16))
v.addWidget(text('숫자 비교 · Tabular Numerals (tnum)',22,600))
for value in ('111,111원     11/11 11:11','888,888원     08/08 08:08','000,000원     00/00 00:00'):v.addWidget(text(value))
capture(w,'font-board.png')

w,v=board(1600,600);v.addWidget(text('Lucide 1.75.0 · SVG 24px / 기본 선 2px',28,700))
grid=QGridLayout();grid.setHorizontalSpacing(24);grid.setVerticalSpacing(16);v.addLayout(grid,1)
items=[('홈','house'),('출고','truck'),('문서 인식','scan-line'),('파레트','package'),('마감·정산','receipt-text'),('달력','calendar-days'),('기준정보','database'),('설정','settings'),('검색','search'),('추가','plus'),('저장','save'),('취소','x'),('삭제','trash-2'),('수정','pencil'),('이전','chevron-left'),('다음','chevron-right'),('도움말','circle-help'),('변경 이력','history'),('확인 필요','triangle-alert'),('완료','circle-check'),('증빙 확인','clipboard-check'),('원본 문서','file-text'),('돌아가기','arrow-left'),('다시 확인','rotate-ccw')]
for i,(title,name) in enumerate(items):
    cell=QWidget();h=QHBoxLayout(cell);h.setContentsMargins(16,8,16,8);h.setSpacing(8)
    pic=QLabel();color=C['danger'] if name=='trash-2' else C['warning'] if name=='triangle-alert' else C['blue'] if name=='save' else C['text']
    pic.setPixmap(icon(name,color).pixmap(QSize(24,24)));pic.setFixedSize(24,24);h.addWidget(pic);h.addWidget(text(title),1);grid.addWidget(cell,i//4,i%4)
v.addWidget(text('중요 동작은 한글 이름을 함께 표시합니다. 작은 도움말·검색 아이콘은 18px, 선 2.5를 사용합니다.',16))
capture(w,'icon-board.png')

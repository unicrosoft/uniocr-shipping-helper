"""Render the eight synthetic views; narrowly verify retained review interactions."""
import argparse,hashlib,importlib.util,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
parser=argparse.ArgumentParser();parser.add_argument('--mode',choices=('before','after'),required=True);args=parser.parse_args()
OUT=ROOT/'output/design/workdori-readable-light-v12-20261119'/args.mode;OUT.mkdir(exist_ok=False)
def audit(event,arguments):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('This design review must not open DBs or networks')
sys.addaudithook(audit)
if args.mode=='after':
    import app as ui
    Surface=ui.Surface;prior=ui.prior
else:
    folder=ROOT/'prototypes/workdori-readable-light-v11';sys.path.insert(0,str(folder))
    import app as old
    Surface=old.Surface;prior=old.prior
from PySide6.QtCore import Qt,QDate,QPoint
from PySide6.QtGui import QFont,QFontDatabase,QFontMetricsF
from PySide6.QtWidgets import QApplication,QPushButton,QLineEdit,QLabel,QTableWidget,QWidget,QVBoxLayout,QHBoxLayout,QCheckBox,QPlainTextEdit,QGridLayout
from PySide6.QtTest import QTest

app=QApplication([])
font_preinstalled='Pretendard' in QFontDatabase.families()
if args.mode=='after':
    ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(ui.tabular(font))
else:
    font_id=QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgun.ttf');QFontDatabase.addApplicationFont('C:/Windows/Fonts/malgunbd.ttf')
    app.setFont(QFont(QFontDatabase.applicationFontFamilies(font_id)[0],12))
s=Surface();s.show()

def settle():app.processEvents();QTest.qWait(50);app.processEvents()
checks=[]
def check(name,condition):
    checks.append(dict(name=name,passed=bool(condition)))
    if not condition:print('FAIL: '+name)
def route(code):
    if args.mode=='after':s.show_screen(code)
    else:
        nav={'N01':'홈','N02':'출고','N05':'출고','N08':'파레트','N10':'파레트','N11':'마감·정산','N12':'일정·업무','N16':'기준정보'}[code]
        s.navigate(nav)
        if code=='N02':s.shipping_tabs.setCurrentIndex(0)
        elif code=='N05':s.open_editor('출고 등록')
        elif code in ('N08','N10'):s.pages['파레트'].setCurrentIndex(0 if code=='N08' else 1)
        elif code=='N12':s.pages['일정·업무'].setCurrentIndex(0);s.calendar_views.setCurrentIndex(0)
        elif code=='N16':s.pages['기준정보'].setCurrentIndex(0)
    settle()
screens=('N01','N02','N05','N08','N10','N11','N12','N16')
for code in screens:
    route(code)
    # Both versions show the exact same day: today and selected date are distinguishable.
    if code=='N12':s.schedule_date.setDate(QDate(2026,11,20));s.calendar_views.setCurrentIndex(0);settle()
    if code=='N01':s.home_shipments.selectRow(3);settle()
    elif code=='N02':s.month_table.selectRow(0);s.day_table.selectRow(3);settle()
    elif code=='N05':s.item_table.selectRow(0);settle()
    elif code=='N10':s.kpp_tables[0].selectRow(0);settle()
    elif code=='N11':
        for t in s.closing_tables:t.selectRow(0)
        settle()
    for edit in s.findChildren(QLineEdit):edit.deselect()
    s.setFocus(Qt.FocusReason.OtherFocusReason);settle()
    image=s.grab();image.save(str(OUT/(code+'.png')))
    check(code+' logical canvas',s.size().width()==1920 and s.size().height()==1080)
    if args.mode=='after':
        from PySide6.QtGui import QFontInfo
        current_widgets=[s.stack.currentWidget(),*s.stack.currentWidget().findChildren(QWidget)]
        check(code+' embedded Pretendard used',all(QFontInfo(w.font()).family()=='Pretendard' for w in current_widgets if w.isVisibleTo(s)))
        check(code+' title 28px bold 700',s.page_title.font().pixelSize()==28 and int(s.page_title.font().weight())==700)
        important=[b for b in current_widgets if isinstance(b,QPushButton) and b.isVisibleTo(s) and b.property('v12Icon') in ('save','x','trash-2')]
        check(code+' important action icons keep readable text',all(b.text().strip() and not b.icon().isNull() for b in important))
        for t in s.stack.currentWidget().findChildren(QTableWidget):
            if t.isVisibleTo(s):
                check(code+' table type 18px',t.font().pixelSize()==18)
                check(code+' header >=50px',t.horizontalHeader().height()>=50)
        visible_buttons=[b for b in s.stack.currentWidget().findChildren(QPushButton) if b.isVisibleTo(s) and not isinstance(b,prior.CalendarCell)]
        check(code+' buttons >=48px',all(b.height()>=48 for b in visible_buttons))
        if code=='N01':
            t=s.home_shipments;delegate=t.itemDelegate()
            check('completed named, no state rewrite',t.item(5,3).text()=='완료' and delegate.colors(t.model().index(5,0))[2]=='complete')
            warning=next(r for r in range(t.rowCount()) if '증빙 확인' in t.item(r,3).text())
            idx=t.model().index(warning,0)
            check('warning selected keeps semantic background',delegate.colors(idx,True)[0]==ui.C['warning_bg'])
            check('urgency separate from state',t.item(0,1).text().startswith('★ ') and '진행 중' in t.item(0,3).text())
        elif code=='N02':
            check('same conditions caption and checked',s.sync.text()=='같은 조건으로 보기' and s.sync.isChecked())
            month=s.month;s.day_input.setDate(QDate(2026,12,3));settle();check('day change leaves month independent',s.month==month)
            s.day_input.setDate(QDate(2026,11,19));s.search.setText('존재하지않는합성검색');settle()
            check('exact empty message',s.month_table.empty_overlay.isVisibleTo(s) and s.month_table.empty_overlay.text()=='조회된 내용이 없습니다.')
            s.search.clear();settle()
        elif code=='N05':
            check('styling does not dirty editor',not s.editor_dirty)
            check('unspecified dates intact',all(s.editor_inputs[k].text()=='미정' for k in ('상차 예정일','하차 예정일','상차 예정시간','도착 요청시간')))
            check('six original item fields',s.item_table.columnCount()==6)
            check('fixed save inside canvas',0<=s.editor_save.mapTo(s,QPoint()).y() and s.editor_save.mapTo(s,QPoint()).y()+s.editor_save.height()<=1080)
            first=s.editor_inputs['거래처'];first.setFocus();QTest.keyClick(first,Qt.Key.Key_Tab);settle()
            check('keyboard next company field',app.focusWidget() is s.editor_inputs['출고 회사'])
        elif code=='N08':
            check('AJ orange alpha retained',s.aj_table.item(0,0).background().color().alpha()==102)
            check('AJ selected remains adjusted',s.aj_table.itemDelegate().colors(s.aj_table.model().index(0,0),True)[2]=='adjusted')
        elif code=='N10':check('KPP four categories',[s.kpp_tabs.tabText(i) for i in range(4)]==['장소별 잔량','출고 내역','회수 내역','수량 조정 이력'])
        elif code=='N11':check('closing exactly two areas',len(s.closing_panels)==2)
        elif code=='N12':
            check('calendar todo 2:1',abs(s.calendar_region.width()/s.todo_region.width()-2)<.015)
            check('today distinct from selection',s.schedule_date.date().toPython()!=prior.TODAY)
            check('style alone does not dirty journal',not s.comment_dirty)
            check('todo actions fit their card',all(b.mapTo(b.parentWidget(),QPoint()).y()+b.height()<=b.parentWidget().height() for b in s.todo_entries.findChildren(QPushButton)))
        elif code=='N16':
            delegate=s.customer_table.itemDelegate();idx=s.customer_table.model().index(0,0)
            check('normal row hover differs from selection',delegate.colors(idx,True)!=delegate.colors(idx,False,True))
            s.customer_search.setText('없는거래처');settle();check('customer empty state exact',s.customer_detail.toPlainText()=='조회된 내용이 없습니다.')
            s.customer_search.clear();settle()

        # Every table in the current representative screen: selection must not
        # change row geometry, text anchors, wrapping, raw values or item fonts.
        from PySide6.QtWidgets import QStyleOptionViewItem,QStyle
        for table in s.stack.currentWidget().findChildren(QTableWidget):
            if not table.isVisibleTo(s) or not table.rowCount():continue
            d=table.itemDelegate();idx=table.model().index(0,0)
            option=QStyleOptionViewItem();d.initStyleOption(option,idx);option.rect=table.visualRect(idx)
            before_geometry=([table.rowHeight(r) for r in range(table.rowCount())],[table.columnWidth(c) for c in range(table.columnCount())],table.visualRect(idx))
            before_data=[[table.item(r,c).text() for c in range(table.columnCount())] for r in range(table.rowCount())]
            normal_plan=d.plan(idx,option);normal_font=d.paint_font(option,False)
            option.state|=QStyle.StateFlag.State_Selected
            selected_plan=d.plan(idx,option);selected_font=d.paint_font(option,True)
            table.selectRow(0);settle()
            after_geometry=([table.rowHeight(r) for r in range(table.rowCount())],[table.columnWidth(c) for c in range(table.columnCount())],table.visualRect(idx))
            check(code+' selected 600 normal 400',int(selected_font.weight())==600 and int(normal_font.weight())==400)
            check(code+' selection leaves geometry and text anchors',before_geometry==after_geometry and normal_plan==selected_plan)
            check(code+' selection preserves raw values',before_data==[[table.item(r,c).text() for c in range(table.columnCount())] for r in range(table.rowCount())])
            check(code+' row/header grid',all(table.rowHeight(r)%8==0 for r in range(table.rowCount())) and table.horizontalHeader().height()==64)
        check(code+' visible layout spacing on grid',all(w.layout().spacing() in (0,8,16,24) or isinstance(w.layout(),QGridLayout) for w in [s.stack.currentWidget(),*s.stack.currentWidget().findChildren(QWidget)] if w.isVisibleTo(s) and w.layout() is not None))

if args.mode=='after':
    from PySide6.QtGui import QRawFont,QFontInfo
    from PySide6.QtSvg import QSvgRenderer
    from PySide6.QtCore import QByteArray,QSize
    from design_assets import FONT_IDS,read_resource,svg_bytes
    check('three bundled weights loaded without system installation',len(FONT_IDS)==3)
    glyph_sample='한글 출고 수량 BOX Long Customer ㈜ 0123456789,.-/★'
    for weight in (400,600,700):
        f=QFont('Pretendard');f.setPixelSize(18);f.setWeight(QFont.Weight(weight));f=ui.tabular(f)
        raw=QRawFont.fromFont(f)
        check(str(weight)+' actual face and Korean English glyphs',QFontInfo(f).family()=='Pretendard' and int(QFontInfo(f).weight())==weight and all(raw.supportsCharacter(ord(ch)) for ch in glyph_sample if not ch.isspace()))
        layout=ui.QTextLayout(glyph_sample,f);layout.beginLayout();line=layout.createLine();line.setLineWidth(1000);layout.endLayout()
        check(str(weight)+' mixed text shaped without fallback',all(run.rawFont().familyName()=='Pretendard' for run in layout.glyphRuns()))
        widths=[QFontMetricsF(f).horizontalAdvance(ch) for ch in '0123456789']
        check(str(weight)+' tabular digits equal width',max(widths)-min(widths)<.01)
    manifest=json.loads((Path(__file__).parent/'assets/manifest.json').read_text(encoding='utf-8'))
    for name,entry in manifest['files'].items():
        if name.startswith(('fonts/','lucide/')):check(name+' resource bytes match official asset',hashlib.sha256(read_resource(name)).hexdigest()==entry['sha256'])
    check('all SVGs parse and render',all(QSvgRenderer(QByteArray(svg_bytes(p.stem,'#182230'))).isValid() for p in (Path(__file__).parent/'assets/lucide').glob('*.svg')))
    for dpr in (1,1.25,1.5):
        pix=ui.icon('save','#155EEF').pixmap(QSize(24,24),dpr)
        check('SVG vector at DPR '+str(dpr),not pix.isNull() and pix.width()>=round(24*dpr))
    from PySide6.QtCore import QItemSelectionModel
    from PySide6.QtWidgets import QAbstractItemView,QGridLayout
    class RecordedDelegate(ui.GridDelegate):
        observed={}
        def paint(self,painter,option,index):
            self.observed[index.row()]=int(self.paint_font(option,bool(option.state&QStyle.StateFlag.State_Selected)).weight())
            super().paint(painter,option,index)
    multi=prior.aligned(('거래처','수량'),(('합성 A · 선택','12'),('합성 B · 선택','24'),('합성 C · 일반','36')),(1,))
    multi.setStyleSheet(ui.stylesheet());multi.setFixedSize(1200,360);multi.setItemDelegate(RecordedDelegate(multi));multi.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
    multi.horizontalHeader().setFixedHeight(64);multi.verticalHeader().setDefaultSectionSize(80)
    for r in (0,1):multi.selectionModel().select(multi.model().index(r,0),QItemSelectionModel.SelectionFlag.Select|QItemSelectionModel.SelectionFlag.Rows)
    multi.show();settle();multi.grab().save(str(OUT/'multi-selection-example.png'))
    check('multi-select paints every selected row 600, ordinary 400',len(multi.selectionModel().selectedRows())==2 and multi.itemDelegate().observed=={0:600,1:600,2:400})
    multi.close()
    check('approved palette unchanged',ui.C==ui.base.C)
    route('N05');inp=s.editor_inputs['거래처'];inp.setFocus();inp.selectAll();QTest.keyClicks(inp,'review edit');settle()
    s.navigate('홈');settle();d=s.dialog
    check('unsaved exactly two actions plus close',set(d.buttons)=={'continue','save'} and len([b for b in d.findChildren(QPushButton) if b.objectName()=='closeDialog'])==1)
    d.buttons['continue'].click();settle();check('unsaved continue preserves text',s.editor_inputs['거래처'].text()=='review edit')
    s.editor_inputs['거래처'].clear();s.request_save();settle()
    check('specific validation remains',bool(s.validation_errors()) and '거래처' in s.dialog.message.text())
    s.dialog.reject();settle();s.editor_inputs['거래처'].setText('합성 거래처 A');s.request_save();settle()
    check('preview save clears dirty',not s.editor_dirty)
    s.open_editor('출고 등록');settle();check('saved preview reopen',s.editor_inputs['거래처'].text()=='합성 거래처 A')
    widths=[]
    for count in (1,5,20):
        s.resize_items(count);settle();widths.append([s.item_table.columnWidth(i) for i in range(6)])
        check(str(count)+' items numeric alignment',all(s.item_table.item(r,2).textAlignment()&Qt.AlignmentFlag.AlignRight for r in range(count)))
    check('1/5/20 stable item columns',widths[0]==widths[1]==widths[2])
    s.editor_dirty=False;s.return_editor();route('N12')
    s.todo_input.setText('合成'.replace('合成','합성')+' 긴 할 일');s.add_todo();settle()
    check('todo added',any(w.text()=='합성 긴 할 일' for w in s.todo_entries.findChildren(QCheckBox)))
    cb=s.todo_entries.findChildren(QCheckBox)[0];cb.click();settle();check('todo check memory only',cb.isChecked())
    route('N08');s.open_editor('AJ 전표 수정');settle();s.request_save();settle()
    check('AJ save still asks confirmation',s.dialog is not None and set(s.dialog.buttons)=={'cancel','save'})
    s.dialog.buttons['cancel'].click();settle();check('AJ cancel keeps editor',s.active_editor is not None and s.editor_inputs['수량'].text()=='12')
    s.editor_dirty=False;s.return_editor()

    # Actual Qt controls, separate from the eight full-screen views, for the design key.
    key=QWidget();key.setObjectName('surface');key.setStyleSheet(ui.stylesheet());key.setFixedSize(1600,400)
    v=QVBoxLayout(key);v.setContentsMargins(24,20,24,20)
    v.addWidget(prior.label('조작 요소 · 상태와 선택은 별도로 표시','section'))
    buttons=prior.row(prior.button('변경 사항 저장',primary=True),prior.button('취소'),prior.button('삭제'),prior.button('현재 사용 불가',enabled=False),stretch=True)
    buttons.findChildren(QPushButton)[2].setProperty('danger',True);v.addWidget(buttons)
    normal=QLineEdit('입력 가능한 값');readonly=QLineEdit('읽기 전용 · 수정 불가');readonly.setReadOnly(True)
    error=QLineEdit();error.setPlaceholderText('거래처를 입력해 주세요');error.setProperty('invalid',True)
    from PySide6.QtGui import QPalette,QColor
    pal=error.palette();pal.setColor(QPalette.ColorRole.PlaceholderText,QColor('#475467'));error.setPalette(pal)
    v.addWidget(prior.row(normal,readonly,error));v.addWidget(prior.label('필수 항목 누락: 거래처가 비어 있습니다. 입력 후 다시 저장해 주세요.','warning'))
    state=prior.row()
    for name,fg,bg in [('완료',ui.C['success'],ui.C['success_bg']),('진행',ui.C['info'],ui.C['info_bg']),('확인 필요',ui.C['warning'],ui.C['warning_bg']),('오류',ui.C['danger'],ui.C['danger_bg']),('대기',ui.C['waiting'],ui.C['waiting_bg']),('취소',ui.C['cancelled'],ui.C['cancelled_bg'])]:
        lab=prior.label(name);lab.setStyleSheet(f'color:{fg};background:{bg};border:1px solid {fg};padding:10px;border-radius:5px;');state.layout().addWidget(lab)
    v.addWidget(state);key.show();normal.setFocus();settle();key.grab().save(str(OUT/'components.png'));key.close()

result={'mode':args.mode,'canvas':[1920,1080],'qt_platform':'offscreen','scale_factor':'1',
    'checks':checks,'passed':sum(x['passed'] for x in checks),'failed':sum(not x['passed'] for x in checks),
    'font_preinstalled_before_app_load':font_preinstalled,
    'not_verified':['actual Windows 100/125/150 percent monitor scaling','elderly user study','product EXE behavior','real DB and originals (not accessed)']}
(OUT/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:result[k] for k in ('mode','passed','failed')},ensure_ascii=False))
s.close();app.processEvents()
raise SystemExit(1 if result['failed'] else 0)

"""v1.3: only N02, N10, N11 and N12. Synthetic, memory-only UI review."""
from pathlib import Path
import sys,importlib.util,re
from functools import lru_cache
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'workdori-readable-light-v12'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('readability_v12',OLD/'app.py')
base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
from design_assets import load_fonts,tabular,icon,SvgEngine
from PySide6.QtCore import Qt,QSize,QResource,QFile,QByteArray,QRectF,QPoint,QTimer
from PySide6.QtGui import QFont,QIcon,QKeySequence,QShortcut
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QLineEdit,QCheckBox,QFrame,
    QVBoxLayout,QHBoxLayout,QGridLayout,QRadioButton,QButtonGroup,QDateEdit,QScrollArea,QSizePolicy)
h=base.prior;C=base.C;GRID=base.GRID;GridDelegate=base.GridDelegate
SCREENS={k:base.SCREENS[k] for k in ('N02','N10','N11','N12')}
EXTRA_LOADED=False

@lru_cache(maxsize=16)
def extra_data(name,color):
    f=QFile(':/workdori-v13/icons/'+name+'.svg')
    if not f.open(QFile.OpenModeFlag.ReadOnly):raise RuntimeError('시제품 아이콘을 열지 못했습니다.')
    data=bytes(f.readAll());f.close();return data.replace(b'stroke="currentColor"',f'stroke="{color}"'.encode())
class ExtraEngine(SvgEngine):
    def clone(self):return ExtraEngine(self.name,self.color,self.disabled,self.stroke)
    def paint(self,painter,rect,mode,state):
        data=extra_data(self.name,self.disabled if mode==QIcon.Mode.Disabled else self.color)
        QSvgRenderer(QByteArray(data)).render(painter,QRectF(rect))
@lru_cache(maxsize=8)
def extra_icon(name,color='#182230'):return QIcon(ExtraEngine(name,color,C['helper']))

class TaskLabel(QLabel):
    def __init__(self,title,check):
        super().__init__(title);self.check=check;self.setWordWrap(True);self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        self.setToolTip(title)
    def mouseReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.check.click();event.accept()
        else:super().mouseReleaseEvent(event)

class Surface(base.Surface):
    def __init__(self):
        global EXTRA_LOADED
        self._v13_ready=False;self.todo_cards=[];self._calendar_widths=None;self._calendar_pending=False;self._footer_original=None
        if not EXTRA_LOADED:
            if not QResource.registerResource(str(HERE/'assets/extra-icons.rcc')):raise RuntimeError('시제품 추가 아이콘을 불러오지 못했습니다.')
            EXTRA_LOADED=True
        super().__init__();self._v13_ready=True
        for label in self.findChildren(QLabel):
            if label.text().startswith('디자인 검토용 · 합성 자료'):self._footer_label=label;self._footer_original=label.text();break
    def current_review(self):
        if self.active_editor is not None:return None
        nav=self.current_nav
        if nav=='출고' and self.shipping_tabs.currentIndex()==0:return 'N02'
        if nav=='파레트' and self.pages['파레트'].currentIndex()==1:return 'N10'
        if nav=='마감·정산':return 'N11'
        if nav=='일정·업무' and self.pages['일정·업무'].currentIndex()==0:return 'N12'
        return None
    def mark_version(self):
        if self._footer_original is not None:
            self._footer_label.setText(self._footer_original.replace('v1.2','v1.3') if self.current_review() else self._footer_original)
    def navigate(self,key,*,force=False):
        super().navigate(key,force=force)
        if getattr(self,'_v13_ready',False):self.finish_views();self.mark_version()
    def show_screen(self,code):
        super().show_screen(code);self.finish_views();self.mark_version()
    def apply_grid(self,root):
        super().apply_grid(root)
        if getattr(self,'_v13_ready',False):self.finish_views()
    def apply_skin(self,root):
        super().apply_skin(root)
        if getattr(self,'_v13_ready',False):self.finish_views()
    def finish_views(self):
        if hasattr(self,'month_display'):
            self.month_display.setFixedSize(208,48)
            self.day_input.setFixedSize(208,48);self.day_input.lineEdit().setMinimumHeight(0)
            for b in self.n02_previous+self.n02_next:b.setFixedSize(128,48)
            for b in self.n02_today:b.setFixedSize(112,48)
            # Match the native QDateEdit's text origin and baseline, not just its frame.
            self.month_display.setTextMargins(0,2,0,0)
        if hasattr(self,'kpp_columns'):self.kpp_columns.layout().setSpacing(24)
        if hasattr(self,'month_grid'):
            if self._calendar_widths:self.set_calendar_spacing()
            elif not self._calendar_pending:
                self._calendar_pending=True;QTimer.singleShot(0,self.capture_calendar_widths)
        for task in self.todo_cards:
            task['head'].layout().setHorizontalSpacing(8);task['head'].layout().setVerticalSpacing(0)
            task['menu'].layout().setContentsMargins(8,8,8,8);task['menu'].layout().setSpacing(8)
            task['menu'].setFixedSize(184,120);task['more'].setFixedSize(48,48)
            task['more'].setIcon(extra_icon('ellipsis',C['blue'] if task['more'].isChecked() else C['text']))
            task['card'].setMinimumHeight(240 if task['menu'].isVisibleTo(task['card']) else 104)

    # N02: same four controller columns, with an aligned yyyy.MM prefix.
    def shipment_lists(self):
        page=super().shipment_lists()
        month=self.month_table.parentWidget();day=self.day_table.parentWidget()
        ml=month.layout();dl=day.layout();old_month=ml.itemAt(1).widget();old_day=dl.itemAt(1).widget()
        original_title=self.month_title
        self.month_display=QLineEdit();self.month_display.setReadOnly(True);self.month_display.setAccessibleName('월별 조회 연도와 월')
        self.month_display.setToolTip('월별 조회 범위입니다. 이전 달·다음 달로 변경하며 일별 날짜와 독립입니다.')
        self.month_title=self.month_display;original_title.hide();original_title.setParent(page)
        self.day_input.setStyleSheet('QDateEdit {padding:0px 16px;} QDateEdit QLineEdit {padding:0;border:none;background:transparent;}')
        self.n02_previous=[self.month_prev,h.button('이전 날',lambda:self.day_input.setDate(self.day_input.date().addDays(-1)))]
        self.n02_next=[self.month_next,h.button('다음 날',lambda:self.day_input.setDate(self.day_input.date().addDays(1)))]
        self.n02_today=[self.month_today,h.button('오늘',lambda:self.day_input.setDate(h.QDate(2026,11,19)))]
        self.n02_control_rows=[]
        for layout,old,value,i in ((ml,old_month,self.month_display,0),(dl,old_day,self.day_input,1)):
            controls=h.row(value,self.n02_previous[i],self.n02_next[i],self.n02_today[i],stretch=True)
            layout.removeWidget(old);layout.insertWidget(1,controls);old.hide();old.deleteLater();self.n02_control_rows.append(controls)
        self.refresh_lists();return page
    def refresh_lists(self,*args):
        super().refresh_lists(*args)
        if hasattr(self,'month_display'):self.month_display.setText(f'{self.month[0]}.{self.month[1]:02d}')

    # N10: reparent the existing three summaries and four detail tabs.
    def kpp(self):
        page=super().kpp();v=page.layout();summaries=v.itemAt(2).widget();tabs=self.kpp_tabs
        cards=[summaries.layout().itemAt(i).widget() for i in range(summaries.layout().count())]
        left,lv=h.column(h.label('합계 · 장소별 잔량','section'));left.setFixedWidth(360)
        for card in cards:summaries.layout().removeWidget(card);lv.addWidget(card)
        lv.addStretch();right,rv=h.column(h.label('상세 목록','section'),tabs);rv.setStretch(1,1)
        v.removeWidget(summaries);v.removeWidget(tabs);summaries.hide();summaries.deleteLater()
        columns=QWidget();layout=QHBoxLayout(columns);layout.setContentsMargins(0,0,0,0);layout.setSpacing(24);layout.addWidget(left);layout.addWidget(right,1)
        v.insertWidget(2,columns,1);self.kpp_columns=columns;self.kpp_summary_region=left;self.kpp_detail_region=right
        return page

    # N11: carrier selection is a display filter over unchanged synthetic rows.
    def closing(self):
        page=super().closing();freight=self.closing_panels[0];layout=freight.layout()
        self.carrier_group=QButtonGroup(page);self.carrier_buttons={};controls=h.row(h.label('운송업체','muted'),stretch=True)
        for i,name in enumerate(('전체','제이엘','고쏙')):
            b=QRadioButton(name);b.setProperty('v13Carrier',True);b.setFixedSize(112,48);self.carrier_group.addButton(b,i);self.carrier_buttons[name]=b
            b.setStyleSheet('QRadioButton {spacing:8px;padding:4px 8px;} QRadioButton::indicator {width:20px;height:20px;border:2px solid #718096;border-radius:12px;background:white;} QRadioButton::indicator:checked {width:12px;height:12px;border:6px solid #155EEF;border-radius:12px;background:white;}')
            controls.layout().insertWidget(i+1,b);b.toggled.connect(lambda checked,n=name:self.filter_freight(n) if checked else None)
        layout.insertWidget(1,controls);self.carrier_buttons['전체'].setChecked(True)
        self.freight_total_label=self.closing_totals[0].layout().itemAt(1).widget()
        conditions=page.layout().itemAt(1).widget();self.closing_dates=conditions.findChildren(QDateEdit)
        self.applied_period=tuple(d.date().toString('yyyy.MM.dd') for d in self.closing_dates)
        self.print_button=h.button('증빙 인쇄',self.open_print_scope);self.print_button.setIcon(extra_icon('printer'));self.print_button.setIconSize(QSize(24,24))
        conditions.layout().addWidget(self.print_button)
        self.closing_applied=h.label('','muted');page.layout().insertWidget(2,self.closing_applied)
        for d in self.closing_dates:d.dateChanged.connect(self.update_print_gate)
        self.filter_freight('전체');return page
    def filter_freight(self,name):
        if not hasattr(self,'closing_tables') or not self.closing_tables:return
        t=self.closing_tables[0]
        for r in range(t.rowCount()):t.setRowHidden(r,name!='전체' and t.item(r,0).text().split(' ')[0]!=name)
        visible=[r for r in range(t.rowCount()) if not t.isRowHidden(r)]
        if visible and t.currentRow() not in visible:t.selectRow(visible[0])
        self.current_carrier=name
        if hasattr(self,'freight_total_label'):
            amount=self.freight_amount(visible)
            self.freight_total_label.setText(f'{name} · {len(visible)}건\n현재 조회 확정 운임 '+(f'{amount:,}원' if amount is not None else '확인 필요'))
            self.update_print_gate()
    def freight_amount(self,rows):
        values=[self.closing_tables[0].item(r,2).text() for r in rows]
        if not all(re.fullmatch(r'[0-9,]+원',value) for value in values):return None
        return sum(int(value[:-1].replace(',','')) for value in values)
    def update_print_gate(self,*_):
        if not hasattr(self,'applied_period'):return
        pending=tuple(d.date().toString('yyyy.MM.dd') for d in self.closing_dates)!=self.applied_period
        self.print_button.setEnabled(not pending)
        self.closing_applied.setText('현재 표시: '+' ~ '.join(self.applied_period)+' · 운송비 '+self.current_carrier+' / AJ 전체'+(' · 변경한 기간은 아직 조회되지 않았습니다.' if pending else ' · 합성 자료'))
        self.print_button.setToolTip('변경한 기간 조회는 이 시제품에 연결되지 않았습니다. 현재 표시 기간으로 되돌려 주세요.' if pending else '현재 화면의 출력 대상·범위 확인 시연입니다. 실제 인쇄는 연결하지 않았습니다.')
    def print_snapshot(self):
        freight=self.closing_tables[0];aj=self.closing_tables[1]
        visible=[r for r in range(freight.rowCount()) if not freight.isRowHidden(r)]
        aj_values=[aj.item(r,1).text() for r in range(aj.rowCount())]
        aj_quantity=sum(int(value[:-1].replace(',','')) for value in aj_values) if all(re.fullmatch(r'[0-9,]+판',value) for value in aj_values) else None
        return dict(period=self.applied_period,carrier=self.current_carrier,
            freight_rows=tuple(tuple(freight.item(r,c).text() for c in range(freight.columnCount())) for r in visible),
            aj_rows=tuple(tuple(aj.item(r,c).text() for c in range(aj.columnCount())) for r in range(aj.rowCount())),
            amount=self.freight_amount(visible),aj_quantity=aj_quantity)
    def open_print_scope(self):
        if not self.print_button.isEnabled():return
        snapshot=self.print_snapshot();self.last_print_snapshot=snapshot
        d=h.Prompt(self,'증빙 인쇄 · 대상과 범위 확인','현재 조회 자료의 출력 범위를 확인하는 시제품입니다. 실제 인쇄·회사 양식은 연결하지 않았습니다.',(('닫기','close'),('인쇄 · 양식 검토 중','print')))
        d.resize(1000,720);d.buttons['print'].setEnabled(False)
        a=QCheckBox('운송비 마감');b=QCheckBox('AJ 파레트 마감');a.setChecked(True);b.setChecked(True)
        summary=h.text_view();summary.setMinimumHeight(280)
        d.layout().insertWidget(2,h.row(a,b,stretch=True));d.layout().insertWidget(3,summary,1)
        def refresh():
            lines=['조회 기간  '+' ~ '.join(snapshot['period'])]
            if a.isChecked():lines.extend(['운송비 대상  '+snapshot['carrier'],f"운송비 내역  {len(snapshot['freight_rows'])}건",'확정 운임 합계  '+(f"{snapshot['amount']:,}원" if snapshot['amount'] is not None else '확인 필요')])
            if b.isChecked():lines.extend([f"AJ 대상  전체 {len(snapshot['aj_rows'])}건",'문서 기재 수량 합계  '+(f"{snapshot['aj_quantity']:,}판" if snapshot['aj_quantity'] is not None else '확인 필요')+' · 실제 이동과 별도'])
            if not a.isChecked() and not b.isChecked():lines.append('출력할 대상을 선택해 주세요.')
            lines.extend(['','선택 행만이 아닌 현재 조회 결과 전체가 대상입니다.','출력 항목·인쇄 양식은 별도 검토합니다.','실제 인쇄나 마감 완료 처리는 하지 않습니다.'])
            summary.setPlainText('\n'.join(lines))
        a.toggled.connect(refresh);b.toggled.connect(refresh);refresh()
        self.print_targets=(a,b);self.print_summary=summary;self.open_custom(d,lambda choice:None)

    # N12: same calendar cell sizes; only the horizontal gap is halved.
    def capture_calendar_widths(self):
        self._calendar_pending=False
        if not hasattr(self,'month_buttons') or not self.month_buttons or not self.month_grid.parentWidget().isVisibleTo(self):return
        buttons=self.month_buttons[:7]
        if min(b.width() for b in buttons)<80:
            self._calendar_pending=True;QTimer.singleShot(20,self.capture_calendar_widths);return
        self._calendar_widths=tuple(b.width() for b in buttons);self.calendar_spacing_before=(24,self.month_grid.verticalSpacing())
        self.set_calendar_spacing()
    def set_calendar_spacing(self):
        if not self._calendar_widths:return
        self.month_grid.setHorizontalSpacing(12);self.month_grid.setVerticalSpacing(self.calendar_spacing_before[1])
        for c,width in enumerate(self._calendar_widths):self.month_grid.setColumnMinimumWidth(c,width);self.month_grid.setColumnStretch(c,0)
        widget=self.month_grid.parentWidget();widget.setFixedWidth(sum(self._calendar_widths)+6*12)
        widget.parentWidget().layout().setAlignment(widget,Qt.AlignmentFlag.AlignLeft)
    def add_todo(self,title=None):
        if isinstance(title,bool):title=None
        value=title if title is not None else self.todo_input.text().strip()
        if not value:self.todo_notice.setText('할 일을 입력한 뒤 추가해 주세요.');return
        card,v=h.box();card.setMinimumHeight(104)
        check=QCheckBox();check.setFixedSize(28,48);check.setAccessibleName(value)
        title_label=TaskLabel(value,check);more=h.button('');more.setCheckable(True);more.setFixedSize(48,48);more.setIcon(extra_icon('ellipsis'));more.setIconSize(QSize(24,24));more.setAccessibleName('더보기 · '+value);more.setToolTip('할 일 수정·삭제')
        more.setStyleSheet('QPushButton:checked {background:#E8F0FF;border:1px solid #155EEF;}')
        head=QWidget();head_layout=QGridLayout(head);head_layout.setContentsMargins(0,0,0,0);head_layout.setHorizontalSpacing(8);head_layout.addWidget(check,0,0);head_layout.addWidget(title_label,0,1);head_layout.addWidget(more,0,2);head_layout.setColumnStretch(1,1)
        menu=QFrame();menu.setObjectName('todoActionMenu');menu.setStyleSheet('QFrame#todoActionMenu {background:#FFFFFF;border:1px solid #CBD5E1;border-radius:8px;}');mv=QVBoxLayout(menu);mv.setContentsMargins(8,8,8,8);mv.setSpacing(8)
        edit=h.button('수정');delete=h.button('삭제');mv.addWidget(edit);mv.addWidget(delete);menu.setFixedSize(184,120);menu.hide()
        menu_row=h.row(stretch=True);menu_row.layout().addWidget(menu);menu_row.hide();v.addWidget(head);v.addWidget(menu_row)
        task=dict(card=card,head=head,check=check,label=title_label,more=more,menu=menu,menu_row=menu_row,edit=edit,delete=delete,text=value)
        self.todo_cards.append(task);self.todo_layout.insertWidget(self.todo_layout.count()-1,card)
        check.toggled.connect(lambda done:self.todo_notice.setText('완료 표시를 바꿨습니다. 시제품 실행 중에만 유지됩니다.'))
        more.toggled.connect(lambda opened,t=task:self.toggle_task_menu(t,opened))
        edit.clicked.connect(lambda checked=False,t=task:self.edit_task(t));delete.clicked.connect(lambda checked=False,t=task:self.delete_task(t))
        escape=QShortcut(QKeySequence('Esc'),menu);escape.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut);escape.activated.connect(lambda:more.setChecked(False));task['escape']=escape
        self.todo_input.clear();self.apply_skin(card)
    def toggle_task_menu(self,task,opened):
        if opened:
            for other in self.todo_cards:
                if other is not task:other['more'].setChecked(False)
        task['menu_row'].setVisible(opened);task['menu'].setVisible(opened);task['more'].setAccessibleDescription('메뉴 펼침' if opened else '메뉴 접힘');self.finish_views()
        if opened:task['edit'].setFocus();QTimer.singleShot(0,lambda:self.ensure_task_visible(task))
    def ensure_task_visible(self,task):
        area=self.todo_entries.parentWidget()
        while area is not None and not isinstance(area,QScrollArea):area=area.parentWidget()
        if area is not None:area.ensureWidgetVisible(task['menu'],16,16)
    def edit_task(self,task):
        task['more'].setChecked(False)
        d=h.Prompt(self,'할 일 수정','업무명을 수정하세요.',(('취소','cancel'),('저장','save')));field=QLineEdit(task['text']);d.layout().insertWidget(2,field)
        field.textChanged.connect(lambda value:d.buttons['save'].setEnabled(bool(value.strip())))
        def picked(choice):
            if choice=='save' and field.text().strip():
                task['text']=field.text().strip();task['label'].setText(task['text']);task['label'].setToolTip(task['text']);task['check'].setAccessibleName(task['text']);task['more'].setAccessibleName('더보기 · '+task['text'])
        self.todo_edit_field=field;self.open_custom(d,picked)
    def delete_task(self,task):
        task['more'].setChecked(False)
        def picked(choice):
            if choice=='confirm':self.todo_cards.remove(task);self.todo_layout.removeWidget(task['card']);task['card'].deleteLater()
        self.prompt('할 일 삭제',task['text']+'\n선택한 합성 할 일을 삭제할까요?',(('취소','cancel'),('삭제','confirm')),picked)

class Window(base.Window):
    def __init__(self):
        base.base.base.QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · 네 화면 수정 시안 v1.3')
        self.surface=Surface();container=QWidget();v=QVBoxLayout(container)
        choose=base.base.base.QComboBox();self.preview_selector=choose;choose.addItems([k+' · '+value[1] for k,value in SCREENS.items()]);choose.currentTextChanged.connect(lambda text:self.surface.show_screen(text.split(' · ')[0]))
        v.addWidget(choose);area=QScrollArea();area.setWidget(self.surface);v.addWidget(area,1);self.setCentralWidget(container);self.resize(1600,1000);self.surface.show_screen('N02')
def main():
    app=QApplication.instance() or QApplication([]);load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(tabular(font));window=Window();window.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())

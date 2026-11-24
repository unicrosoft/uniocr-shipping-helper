"""Human-readable local draft list. Selection and search never write data."""
from datetime import datetime
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import QDialog,QVBoxLayout,QGridLayout,QComboBox,QTableWidgetItem,QSplitter,QPushButton,QHeaderView
from uni_ui.design import apply_design,label,button,line_edit,multiline_edit,table,row
from uni_ui.design.tables import STATUS_ROLE
from work_draft_index import KINDS


def date_text(value):
    try:return datetime.fromisoformat(value).strftime('%Y.%m.%d\n%H:%M')
    except (ValueError,TypeError):return '시각 미기록'


class DraftBrowser(QDialog):
    def __init__(self,parent,index,resume,*,settings_path=None):
        super().__init__(parent);self.index=index;self.resume=resume;self.items=[];self.filtered=[];self.after=None
        self.settings_path=settings_path
        self.setProperty('uniDesignDialogRoot',True);self.setWindowTitle('임시 작성 목록')
        self.setMinimumSize(480,360)
        layout=QVBoxLayout(self);layout.setSpacing(8)
        layout.addWidget(label('임시 작성 목록','section'))
        self.intro=label('내용 확인 후 이어 쓰기 · 정상 저장과 업무 완료는 별도입니다.','muted');layout.addWidget(self.intro)
        self.setToolTip(self.intro.text())
        filters=QGridLayout();self.query=line_edit(placeholder='제목 또는 내용 검색');self.query.setAccessibleName('임시 작성 검색')
        self.kind=QComboBox();self.kind.setAccessibleName('임시 작성 종류');self.kind.addItem('전체 종류','')
        for key,text in KINDS.items():self.kind.addItem(text,key)
        self.scope=QComboBox();self.scope.setAccessibleName('임시 작성 표시 범위');self.scope.addItem('미반영 자료',False);self.scope.addItem('반영 완료 포함',True)
        self.scope.setToolTip('입력 사본의 반영 완료 이력을 함께 봅니다. 정식 기준정보와 전표는 기존 업무 화면에서 조회합니다.')
        self.refresh_button=button('새로고침',self.reload)
        filters.addWidget(self.query,0,0,1,2);filters.addWidget(self.kind,1,0);filters.addWidget(self.scope,1,1);filters.addWidget(self.refresh_button,1,2)
        filters.setColumnStretch(0,1);filters.setColumnStretch(1,1);layout.addLayout(filters)
        self.count=label('','muted');layout.addWidget(self.count)
        split=QSplitter(Qt.Orientation.Vertical);self.table=table(['종류','제목','작성 구분','저장 시각','상태'],[])
        self.table.setAccessibleName('보관한 임시 작성')
        self.table.setMinimumHeight(self.table.horizontalHeader().minimumHeight()+self.table.verticalHeader().defaultSectionSize()+4)
        self.preview=multiline_edit(read_only=True);self.preview.setAccessibleName('선택한 임시 작성 내용');self.preview.setMinimumHeight(48)
        split.addWidget(self.table);split.addWidget(self.preview);split.setSizes([300,150]);layout.addWidget(split,1)
        from ui_layout import ElidingLabel
        self.notice=ElidingLabel();self.notice.setStyleSheet('color:#9A5700;font-size:16px;');layout.addWidget(self.notice)
        self.continue_button=button('이어 쓰기',self.continue_selected,primary=True,icon_name='pencil')
        self.storage_guide_button=button('자료 보관 안내',self.show_storage_guide)
        layout.addWidget(row(button('닫기',self.reject,icon_name='x'),self.storage_guide_button,self.continue_button))
        self.query.textChanged.connect(self.filter);self.kind.currentIndexChanged.connect(self.filter);self.scope.currentIndexChanged.connect(self.reload)
        self.table.currentCellChanged.connect(self.selected)
        apply_design(self);area=self.screen().availableGeometry();self.resize(min(1080,area.width()-48),min(780,area.height()-48));self.reload()
        self.table.ensurePolished();self.table.horizontalHeader().setSectionResizeMode(3,QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3,self.table.fontMetrics().horizontalAdvance('0000.00.00')+40)
        for control in self.findChildren(QPushButton):control.setAutoDefault(False)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'intro'):
            compact=self.width()<800 or self.height()<600
            self.intro.setVisible(not compact)
            self.layout().setSpacing(4 if compact else 8)

    def show_storage_guide(self):
        from work_storage_guide_ui import show_guide
        show_guide(self,getattr(self.index,'owners',{}),settings_path=self.settings_path)

    def show_notice(self,text):
        self.notice.setText(text);self.notice.setAccessibleDescription(text);self.notice.setVisible(bool(text))

    def current(self):
        i=self.table.currentRow();return self.filtered[i] if 0<=i<len(self.filtered) else None

    def reload(self,*_):
        try:self.items,errors=self.index.collect(include_applied=self.scope.currentData())
        except Exception:
            self.items=[];errors=['임시 작성 목록을 읽지 못했습니다. 기존 자료는 유지합니다. 새로고침해 다시 확인해 주세요.']
        self.read_errors=errors;self.filter()

    def filter(self,*_):
        old=self.current();key=old.key if old else None;q=self.query.text().strip().casefold();kind=self.kind.currentData()
        self.filtered=[i for i in self.items if (not kind or kind==i.kind) and (not q or q in (i.title+'\n'+i.detail).casefold())]
        with QSignalBlocker(self.table):
            self.table.setRowCount(len(self.filtered))
            for r,item in enumerate(self.filtered):
                mode='입력 사본 · 기존 기록 수정' if item.family=='working' and item.record['source_ref'] else '입력 사본 · 새 작성' if item.family=='working' else '저장된 임시 자료'
                for c,text in enumerate((KINDS[item.kind],item.title,mode,date_text(item.timestamp),item.status)):
                    cell=QTableWidgetItem(text);cell.setToolTip(item.timestamp if c==3 else text)
                    cell.setData(STATUS_ROLE,'warning' if not item.resumable or item.record.get('needs_recheck') else None);self.table.setItem(r,c,cell)
            selected=next((r for r,i in enumerate(self.filtered) if i.key==key),0 if self.filtered else -1)
            self.table.setCurrentCell(selected,0)
        self.count.setText(str(len(self.filtered))+'건 표시 · 보관 목록 '+str(len(self.items))+'건'+(' · 일부 목록 확인 실패' if self.read_errors else ''))
        self.selected()

    def selected(self,*_):
        item=self.current();self.continue_button.setEnabled(bool(item) and item.resumable)
        self.preview.setPlainText(item.detail if item else '조회된 내용이 없습니다.')
        reason=('반영 결과 확인 필요 상태는 자동으로 다시 적용하지 않습니다. 원기록을 먼저 확인해 주세요.' if item and item.record.get('state')=='pending' else
                '정상 반영된 사본은 조회만 가능합니다. 자동으로 다시 만들지 않습니다.' if item and item.record.get('state')=='applied' else
                '복원 후 재확인 자료입니다. 이어 쓸 때 현재 원기록과 다시 대조합니다.' if item and item.record.get('needs_recheck') else '')
        self.show_notice(' · '.join([*self.read_errors,reason]).strip(' ·'))
        self.continue_button.setToolTip(reason or '선택한 자료의 입력창을 엽니다. 자동 저장·완료는 하지 않습니다.')

    def continue_selected(self):
        item=self.current()
        if not item or not item.resumable:return
        try:
            after=self.resume(item,self)
            if after:
                self.after=after;self.accept()
            else:self.reload()
        except Exception as exc:
            from uni_data.drafts import DraftError
            from shipping_store import ShippingError
            from work_journal.store import JournalError
            from work_calendar.rules import CalendarError
            self.show_notice(str(exc) if isinstance(exc,(DraftError,ShippingError,JournalError,CalendarError)) else
                '이어 쓰기를 열지 못했습니다. 현재 입력과 임시 자료는 유지합니다. 새로고침 후 다시 확인해 주세요.')

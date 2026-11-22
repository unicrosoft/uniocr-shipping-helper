"""Offline XLSX review: explicit columns, row, target and final confirmation."""
import threading
from PySide6.QtCore import Qt, QObject, Signal, QRunnable, QThreadPool, QSignalBlocker, QEvent, QRectF, QLineF
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (QDialog, QWidget, QVBoxLayout, QGridLayout, QComboBox,
    QSpinBox, QFileDialog, QTableWidgetItem, QHeaderView)
from uni_ui.design import apply_design, label, button, row, table, scroll
from uni_ui.design.tables import RowDelegate
from reference_ui import confirm
from shipping_store import ShippingError
from catalog_ui import CatalogEditor, CAPTIONS, product_caption, fit_dialog
from uni_data.catalog_data import PRODUCT_FIELDS
from catalog_xlsx import read, candidate, commit


class ReadSignals(QObject):
    finished=Signal(object, str)


class ReadJob(QRunnable):
    def __init__(self,path):
        super().__init__();self.path=path;self.cancel=threading.Event();self.signals=ReadSignals()

    def run(self):
        try:self.signals.finished.emit(read(self.path,self.cancel),'')
        except Exception as exc:self.signals.finished.emit(None,str(exc) or '엑셀 읽기를 마치지 못했습니다. 원본과 기존 자료는 유지합니다.')


class ReviewCheckDelegate(RowDelegate):
    """Shared selection colors plus a visible 24px checkbox; only this column toggles."""
    def __init__(self,view):
        super().__init__(view);view.installEventFilter(self)

    def eventFilter(self,watched,event):
        # Read-only table cells do not enter Qt's keyboard edit delegate.
        # Handle Space on the checkbox column without enabling text editing.
        if event.type()==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Space:
            index=watched.currentIndex()
            if index.isValid() and index.column()==0:
                if event.isAutoRepeat():return True
                if index.flags() & Qt.ItemFlag.ItemIsEnabled and index.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                    checked=index.data(Qt.ItemDataRole.CheckStateRole) in (Qt.CheckState.Checked,Qt.CheckState.Checked.value)
                    watched.model().setData(index,Qt.CheckState.Unchecked.value if checked else Qt.CheckState.Checked.value,Qt.ItemDataRole.CheckStateRole)
                return True
        return False

    def plan(self,index,option):
        return tuple((x+40,y,text) for x,y,text in super().plan(index,option))

    def paint(self,painter,option,index):
        super().paint(painter,option,index)
        enabled=bool(index.flags() & Qt.ItemFlag.ItemIsEnabled)
        checked=index.data(Qt.ItemDataRole.CheckStateRole) in (Qt.CheckState.Checked,Qt.CheckState.Checked.value)
        box=QRectF(option.rect.left()+16,option.rect.center().y()-12,24,24)
        painter.save();painter.setBrush(QColor('#155EEF' if checked else '#FFFFFF' if enabled else '#EAECF0'))
        painter.setPen(QPen(QColor('#155EEF' if checked else '#718096'),2));painter.drawRoundedRect(box,4,4)
        if checked:
            painter.setPen(QPen(QColor('white'),2.5));painter.drawLine(QLineF(box.left()+5,box.top()+12,box.left()+10,box.top()+17))
            painter.drawLine(QLineF(box.left()+10,box.top()+17,box.left()+20,box.top()+6))
        painter.restore()

    def editorEvent(self,event,model,option,index):
        if not index.flags() & Qt.ItemFlag.ItemIsEnabled or not index.flags() & Qt.ItemFlag.ItemIsUserCheckable:return False
        activate=event.type()==QEvent.Type.MouseButtonRelease and event.button()==Qt.MouseButton.LeftButton and option.rect.contains(event.position().toPoint())
        if activate:
            checked=index.data(Qt.ItemDataRole.CheckStateRole) in (Qt.CheckState.Checked,Qt.CheckState.Checked.value)
            return model.setData(index,Qt.CheckState.Unchecked.value if checked else Qt.CheckState.Checked.value,Qt.ItemDataRole.CheckStateRole)
        return False


class ImportDialog(QDialog):
    def __init__(self,owner,parent=None):
        super().__init__(parent);self.owner=owner;self.document=None;self.job=None;self.closing=False
        self.decisions={};self.checks={};self.setWindowTitle('xlsx 가져오기 검수');self.resize(1500,900);self.setMinimumSize(680,460)
        outer=QVBoxLayout(self);outer.setSpacing(16)
        self.mapping_toggle=button('열 연결 접기',self.toggle_mapping,icon_name='chevron-down')
        outer.addWidget(row(label('엑셀 가져오기 검수','title'),self.mapping_toggle))
        self.open_button=button('xlsx 파일 선택',self.open_file,icon_name='file-text')
        self.kind=QComboBox();self.kind.addItem('제품·규격·적재 기준','products');self.kind.addItem('현재 단가','prices')
        self.sheet=QComboBox();self.header=QSpinBox();self.header.setRange(1,10000)
        outer.addWidget(row(self.open_button,self.kind,label('시트'),self.sheet,label('제목 행'),self.header))
        self.mapping_body=QWidget();self.mapping_layout=QGridLayout(self.mapping_body);self.mapping_layout.setSpacing(8)
        self.mapping_scroll=scroll(self.mapping_body);self.mapping_scroll.setMaximumHeight(264)
        outer.addWidget(self.mapping_scroll);self.mappings={}
        self.table=table(['반영','원본 행 · 셀 판독값','검수 · 대상 · 변경 내용'],[])
        self.table.setItemDelegateForColumn(0,ReviewCheckDelegate(self.table))
        self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Fixed);self.table.setColumnWidth(0,144)
        outer.addWidget(self.table,1)
        self.notice=label('원본 셀과 수식·공란·병합 위치를 구분합니다. 열 연결 → 행 검수 → 반영 체크 → 최종 확인 순서입니다.','muted');outer.addWidget(self.notice)
        self.review_button=button('선택 행 검수',self.review,icon_name='pencil');self.apply_button=button('선택 행 반영',self.apply,primary=True,icon_name='save')
        outer.addWidget(row(self.review_button,self.apply_button,button('닫기',self.reject)))
        self.kind.currentIndexChanged.connect(self.mapping_changed);self.sheet.currentIndexChanged.connect(self.sheet_changed);self.header.valueChanged.connect(self.reset_rows)
        self.table.currentCellChanged.connect(self.buttons)
        from shipping_design import style_dialog
        style_dialog(self);self.buttons()
        self.table.itemChanged.connect(self.buttons)
        fit_dialog(self,1500,900)

    def toggle_mapping(self):
        show=self.mapping_scroll.isHidden();self.mapping_scroll.setVisible(show)
        self.mapping_toggle.setText('열 연결 접기' if show else '열 연결 펼치기')

    def dirty(self):return bool(self.decisions)

    def may_discard(self):
        return not self.dirty() or confirm(self,'미저장 검수','반영하지 않은 행별 검수 내용을 버릴까요?','변경 버리기')

    def open_file(self):
        if self.job is not None or not self.may_discard():return
        path,_=QFileDialog.getOpenFileName(self,'엑셀 파일 선택','','Excel (*.xlsx)')
        if not path:return
        self.start_read(path)

    def start_read(self,path):
        self.job=ReadJob(path);self.job.signals.finished.connect(self.loaded)
        self.notice.setText('엑셀을 읽는 중입니다. 원본·기존 자료는 변경하지 않습니다. 닫기를 누르면 취소합니다.')
        for c in (self.open_button,self.kind,self.sheet,self.header,self.mapping_body):c.setEnabled(False)
        self.buttons();QThreadPool.globalInstance().start(self.job)

    def loaded(self,document,error):
        self.job=None
        for c in (self.open_button,self.kind,self.sheet,self.header,self.mapping_body):c.setEnabled(True)
        if self.closing:super().reject();return
        if error or document is None:self.notice.setText(error or '엑셀 읽기를 마치지 못했습니다. 다시 선택해 주세요.');self.buttons();return
        self.document=document;self.decisions.clear();self.sheet.blockSignals(True);self.sheet.clear()
        for sheet in document.sheets:self.sheet.addItem(sheet.name)
        self.sheet.blockSignals(False);self.mapping_changed()
        self.notice.setText(document.filename+' · 원본 보관 후 선택한 행만 반영합니다. 수식 실행·공란 채우기·합계행 삭제·자동 병합 없음.')

    def sheet_changed(self,*_):
        # Keep the previous file intact. Changing review context requires explicit
        # discard; restore the previous sheet if the user keeps editing.
        if not self.may_discard():
            with QSignalBlocker(self.sheet):self.sheet.setCurrentIndex(getattr(self,'last_sheet',0))
            return
        self.last_sheet=self.sheet.currentIndex();self.mapping_changed()

    def mapping_changed(self,*_):
        if not self.may_discard():
            with QSignalBlocker(self.kind):self.kind.setCurrentIndex(getattr(self,'last_kind',0))
            return
        self.last_kind=self.kind.currentIndex();self.decisions.clear()
        while self.mapping_layout.count():
            item=self.mapping_layout.takeAt(0)
            if item.widget():item.widget().deleteLater()
        self.mappings={}
        if self.document and self.sheet.currentIndex()>=0:
            sheet=self.document.sheets[self.sheet.currentIndex()];columns=max((len(r) for r in sheet.rows),default=0)
            from openpyxl.utils import get_column_letter
            keys=PRODUCT_FIELDS if self.kind.currentData()=='products' else ('amount','note')
            for i,key in enumerate(keys):
                c=QComboBox();c.addItem('가져오지 않음',None)
                for n in range(columns):c.addItem(get_column_letter(n+1)+'열',n)
                self.mappings[key]=c;self.mapping_layout.addWidget(row(label(CAPTIONS[key]),c),i//3,i%3)
                c.currentIndexChanged.connect(self.columns_changed)
        self.reset_rows(force=True)

    def columns_changed(self,*_):
        if self.decisions and not self.may_discard():
            for key,c in self.mappings.items():
                with QSignalBlocker(c):c.setCurrentIndex(c.findData(self.last_mapping.get(key)))
            return
        self.last_mapping=self.mapping();self.reset_rows(force=True)

    def mapping(self):return {key:c.currentData() for key,c in self.mappings.items() if c.currentData() is not None}

    def reset_rows(self,*_,force=False):
        if not force and not self.may_discard():
            with QSignalBlocker(self.header):self.header.setValue(getattr(self,'last_header',1))
            return
        self.last_header=self.header.value();self.decisions.clear();self.checks={};self.table.setRowCount(0)
        if not self.document or self.sheet.currentIndex()<0:self.buttons();return
        sheet=self.document.sheets[self.sheet.currentIndex()];self.row_numbers=list(range(self.header.value()+1,len(sheet.rows)+1))
        self.table.setRowCount(len(self.row_numbers))
        for i,n in enumerate(self.row_numbers):
            c=QTableWidgetItem('반영');c.setFlags(Qt.ItemFlag.ItemIsSelectable)
            c.setCheckState(Qt.CheckState.Unchecked);self.checks[n]=c;self.table.setItem(i,0,c)
            raw=' / '.join(cell.coordinate+' '+(cell.text or '(공란)')+(' [수식·미계산]' if cell.kind=='f' else ' [오류]' if cell.kind=='e' else '') for cell in sheet.rows[n-1])
            item=QTableWidgetItem(str(n)+'행 · '+raw);item.setToolTip(raw+'\n병합: '+(', '.join(sheet.merged) or '없음'))
            self.table.setItem(i,1,item);self.table.setItem(i,2,QTableWidgetItem('미검수 · 직접 검수 후 반영 가능'))
        self.buttons()

    def buttons(self,*_):
        busy=self.job is not None
        self.review_button.setEnabled(not busy and self.document is not None and self.table.currentRow()>=0 and bool(self.mapping()))
        self.apply_button.setEnabled(not busy and any(c.checkState()==Qt.CheckState.Checked for c in self.checks.values()))

    def review(self):
        i=self.table.currentRow()
        if i<0:return
        n=self.row_numbers[i];kind=self.kind.currentData()
        try:
            seed=candidate(self.document,self.sheet.currentIndex(),n,self.mapping(),kind)
            # A separate explicit target choice precedes the ordinary editor.
            d=QDialog(self);d.setWindowTitle('반영 대상');layout=QVBoxLayout(d)
            layout.addWidget(label('이 행의 대상을 직접 선택해 주세요. 이름이 같아도 자동 병합하지 않습니다.'))
            target=QComboBox();target.addItem('새로 등록',None);records=self.owner.catalog.list(kind)
            for r in records:
                caption=product_caption(r) if kind=='products' else json_price_caption(r)
                target.addItem(caption,r['id'])
            layout.addWidget(target);layout.addWidget(row(button('취소',d.reject),button('검수 계속',d.accept,primary=True)))
            from shipping_design import style_dialog
            style_dialog(d)
            if not d.exec():return
            record=self.owner.catalog.get(kind,target.currentData()) if target.currentData() else None
            editor=CatalogEditor(self.owner,kind,record,self,seed=seed,review=True)
            if not editor.exec():return
            decision=editor.saved|dict(sheet=self.sheet.currentIndex(),row=n,mapping=self.mapping())
            self.decisions[n]=decision;self.checks[n].setFlags(Qt.ItemFlag.ItemIsSelectable|Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsUserCheckable)
            self.checks[n].setCheckState(Qt.CheckState.Unchecked)
            before={key:(record or {}).get(key,'미등록') for key in seed}
            text=('기존 수정' if record else '새로 등록')+' · '+' / '.join(CAPTIONS[k]+': '+before[k]+' → '+(decision['values'][k] or '미정') for k in seed)
            item=QTableWidgetItem(text);item.setToolTip(text);self.table.setItem(i,2,item)
            self.notice.setText('검수는 아직 저장되지 않았습니다. 확인한 행의 반영 체크 후 선택 행 반영을 눌러 주세요.');self.buttons()
        except ShippingError as exc:self.notice.setText(str(exc))

    def apply(self):
        decisions=[self.decisions[n] for n,c in self.checks.items() if c.checkState()==Qt.CheckState.Checked]
        if not decisions:return
        if not confirm(self,'엑셀 선택 행 반영',str(len(decisions))+'개 행의 검수 결과만 저장합니다. 원본 셀과 변경 이력도 보관합니다. 취소하면 기존 자료를 유지합니다.','반영'):return
        try:commit(self.owner,self.document,decisions)
        except ShippingError as exc:self.notice.setText('반영하지 못했습니다. 검수 입력과 기존 자료를 유지합니다. '+str(exc));return
        for n,c in self.checks.items():
            if c.checkState()==Qt.CheckState.Checked:
                c.setCheckState(Qt.CheckState.Unchecked);c.setFlags(Qt.ItemFlag.ItemIsSelectable);self.decisions.pop(n,None)
                self.table.item(self.row_numbers.index(n),2).setText('반영 완료 · 기존 자료에서 다시 수정 가능')
        self.notice.setText(str(len(decisions))+'개 행을 저장했습니다. 다른 행은 변경하지 않았습니다.');self.buttons()

    def reject(self):
        if self.job is not None:
            self.job.cancel.set();self.closing=True;self.notice.setText('읽기 취소 중입니다. 안전하게 끝난 뒤 닫습니다.');return
        if self.may_discard():super().reject()


def json_price_caption(r):
    import json
    from reference_ui import customer_caption
    b=json.loads(r['basis_json'])
    return customer_caption(b['customer'])+' / '+product_caption(b['product'])+' · '+(r['amount'] or '미정')+'원'

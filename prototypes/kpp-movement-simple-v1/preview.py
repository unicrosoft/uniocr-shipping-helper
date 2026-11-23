"""KPP movement-only proposal. Synthetic memory; never imports product/storage."""
from pathlib import Path
from copy import deepcopy
import sys,re
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
from PySide6.QtCore import Qt,QDate
from PySide6.QtWidgets import (QApplication,QWidget,QDialog,QVBoxLayout,QGridLayout,
    QComboBox,QHeaderView,QTableWidgetItem)
from uni_ui.design import apply_design,label,button,line_edit,row,scroll,table,date_edit,Prompt

DAY='2026-11-23'
COMPANIES=['합성 우리 업체 A','합성 우리 업체 B']
PLACES=['합성 가온문구 · 서울 창고','합성 가온문구 · 청주 납품지','합성 한빛상사 · 강릉 창고']

def guard(event,args):
    if event=='sqlite3.connect' or event.startswith(('socket.','winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise PermissionError('UI preview cannot open databases, network or write system settings')

def confirm(parent,title,body,action='저장'):
    d=Prompt(parent,title,body,(('계속 편집','cancel'),(action,'confirm')))
    try:d.exec();return d.choice=='confirm'
    finally:d.deleteLater()

def combo(values,empty='직접 선택'):
    c=QComboBox();c.setMinimumHeight(48);c.addItem(empty);c.addItems(values);return c

def demo_rows():
    return [dict(date=DAY,company=COMPANIES[0],place=PLACES[0],kind='출고',pallet='KPP',size='1100×1100',quantity='72',memo='합성 납품분 · 수량 직접 확인',state='기록됨'),
            dict(date=DAY,company=COMPANIES[0],place=PLACES[1],kind='회수',pallet='KPP',size='1100×1100',quantity='18',memo='합성 현장 회수',state='기록됨'),
            dict(date='2026-11-22',company=COMPANIES[1],place=PLACES[2],kind='출고',pallet='KPP',size='1200×1000',quantity='24',memo='합성 전표와 대조',state='기록됨'),
            dict(date='2026-11-22',company=COMPANIES[0],place=PLACES[0],kind='회수',pallet='KPP',size='1100×1100',quantity='10',memo='합성 중복 입력 · 취소 이력 보존',state='취소')]

class Editor(QDialog):
    def __init__(self,parent=None,record=None):
        super().__init__(parent);self.original=deepcopy(record);self.saved=None
        self.setWindowTitle('KPP 출납 정정' if record else 'KPP 출납 등록');self.resize(960,760)
        outer=QVBoxLayout(self);outer.setContentsMargins(24,24,24,24);outer.setSpacing(16)
        outer.addWidget(label('출납 정정' if record else '출납 등록','title'))
        outer.addWidget(label('실제로 출고하거나 회수한 수량을 직접 기록합니다.','muted'))
        body=QWidget();grid=QGridLayout(body);grid.setContentsMargins(0,0,0,0);grid.setHorizontalSpacing(24);grid.setVerticalSpacing(8)
        self.day=date_edit(QDate.fromString(DAY,Qt.DateFormat.ISODate))
        self.kind=combo(['출고','회수'],'출고 또는 회수 선택')
        self.company=combo(COMPANIES);self.place=combo(PLACES,'거래처 · 납품 장소 선택')
        self.pallet=line_edit(placeholder='직접 입력');self.size=line_edit(placeholder='직접 입력')
        self.quantity=line_edit(placeholder='확인한 수량 · 장');self.memo=line_edit(placeholder='선택 입력')
        self.reason=line_edit(placeholder='정정 사유를 입력하세요')
        fields=[('날짜',self.day),('출납 구분',self.kind),('우리 업체',self.company),('거래처 · 납품 장소',self.place),('파레트 종류',self.pallet),('규격',self.size),('수량 (장)',self.quantity),('메모 · 선택',self.memo)]
        if record:fields.append(('정정 사유',self.reason))
        for i,(name,w) in enumerate(fields):
            y=(i//2)*2;x=i%2;grid.addWidget(label(name),y,x);grid.addWidget(w,y+1,x)
        grid.setColumnStretch(0,1);grid.setColumnStretch(1,1)
        outer.addWidget(scroll(body),1)
        outer.addWidget(label('잔량 계산은 하지 않습니다. 이 기록으로 출고·배송·증빙·AJ 업무가 자동 완료되지 않습니다.','muted'))
        self.notice=label('');outer.addWidget(self.notice)
        self.cancel_button=button('취소',self.reject,icon_name='x');self.save_button=button('저장',self.save,primary=True,icon_name='save')
        controls=row();controls.layout().addStretch();controls.layout().addWidget(self.cancel_button);controls.layout().addWidget(self.save_button);outer.addWidget(controls)
        if record:self.fill(record)
        apply_design(self);self.initial=self.value()
        self.setTabOrder(self.day,self.kind);self.setTabOrder(self.kind,self.company);self.setTabOrder(self.company,self.place);self.setTabOrder(self.place,self.pallet);self.setTabOrder(self.pallet,self.size);self.setTabOrder(self.size,self.quantity);self.setTabOrder(self.quantity,self.memo)
    def fill(self,v):
        self.day.setDate(QDate.fromString(v['date'],Qt.DateFormat.ISODate))
        for c,key in ((self.kind,'kind'),(self.company,'company'),(self.place,'place')):c.setCurrentIndex(c.findText(v[key]))
        for control,key in ((self.pallet,'pallet'),(self.size,'size'),(self.quantity,'quantity'),(self.memo,'memo')):control.setText(v[key])
    def value(self):
        return dict(date=self.day.date().toString(Qt.DateFormat.ISODate),kind=self.kind.currentText() if self.kind.currentIndex() else '',company=self.company.currentText() if self.company.currentIndex() else '',place=self.place.currentText() if self.place.currentIndex() else '',pallet=self.pallet.text(),size=self.size.text(),quantity=self.quantity.text(),memo=self.memo.text(),reason=self.reason.text())
    def save(self):
        v=self.value()
        if not all(v[k].strip() for k in ('kind','company','place','pallet','size')):
            self.notice.setText('출납 구분과 업체·거래처/장소·파레트 정보를 직접 확인해 주세요.');return
        if not re.fullmatch('[0-9]+',v['quantity'].strip()) or int(v['quantity'])<1:
            self.notice.setText('수량은 1 이상의 정수로 입력해 주세요. 입력 내용은 유지됩니다.');return
        if self.original and not v['reason'].strip():self.notice.setText('정정 사유를 입력해 주세요. 이전 기록은 유지됩니다.');return
        if not confirm(self,'출납 기록 저장',v['date']+' · '+v['place']+'\n'+v['kind']+' '+v['quantity']+'장으로 기록할까요?'):
            return
        self.saved=dict(v,state='기록됨');self.accept()
    def reject(self):
        if self.value()!=self.initial and not confirm(self,'미저장 입력','입력 내용을 버리고 닫을까요? 계속 편집하면 입력을 유지합니다.','입력 버리기'):return
        super().reject()

class Preview(QWidget):
    def __init__(self,rows=None):
        super().__init__();self.setWindowTitle('업무돌이 · KPP 출납 UI 검토');self.resize(1920,1080)
        self.rows=deepcopy(demo_rows() if rows is None else rows);self.history=[];self.mapping=[]
        root=QVBoxLayout(self);root.setContentsMargins(24,24,24,16);root.setSpacing(16)
        top=row(label('KPP 출납','title'));top.layout().addStretch();top.layout().addWidget(label('UI 시안 · 합성 자료','muted'));root.addWidget(top)
        tabs=row(button('AJ 전표 · 변경 없음',enabled=False),button('KPP 출납',primary=True));tabs.layout().addStretch();self.new_button=button('출납 등록',self.new_record,primary=True,icon_name='plus');tabs.layout().addWidget(self.new_button);root.addWidget(tabs)
        root.addWidget(label('실제로 출고하거나 회수한 내역을 날짜별로 기록합니다.','muted'))
        self.start=date_edit(QDate(2026,11,1));self.end=date_edit(QDate(2026,11,30));self.kind=combo(['출고','회수'],'전체 출납');self.query=line_edit(placeholder='거래처·납품 장소·메모 검색');self.search=button('조회',self.reload,icon_name='search')
        filters=row(label('기간'),self.start,label('~'),self.end,self.kind,self.query,self.search);filters.layout().setStretch(5,1);root.addWidget(filters)
        title=row(label('출납 내역','section'));title.layout().addStretch();self.count=label('','muted');title.layout().addWidget(self.count);root.addWidget(title)
        self.list=table(['날짜','우리 업체','거래처 · 납품 장소','구분','파레트 종류 · 규격','수량 (장)','메모','기록 상태'],[],numeric_columns=(5,))
        self.list.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        for i,w in enumerate((184,190,320,100,250,110,420,150)):self.list.setColumnWidth(i,w)
        self.list.horizontalHeader().setStretchLastSection(True);self.list.currentCellChanged.connect(self.selection);root.addWidget(self.list,1)
        self.empty=label('등록된 출납 내역이 없습니다. 출납 등록에서 실제 출고 또는 회수한 수량을 기록하세요.');root.addWidget(self.empty)
        self.detail=label('','muted');root.addWidget(self.detail)
        self.edit_button=button('기록 정정',self.edit_record,icon_name='pencil');self.cancel_button=button('기록 취소',self.cancel_record,role='danger',icon_name='trash-2');self.history_button=button('이력',self.show_history,icon_name='history');self.legacy_button=button('기존 기록 보기',self.legacy)
        controls=row(self.edit_button,self.cancel_button,self.history_button);controls.layout().addStretch();controls.layout().addWidget(self.legacy_button);root.addWidget(controls)
        self.status=label('잔량 계산 보류 · 출고 수량과 회수 수량을 빼서 잔량으로 표시하지 않습니다.','muted');root.addWidget(self.status)
        root.addWidget(label('UI 시제품 · 실제 저장 안 됨 · 종료하면 합성 예시로 돌아옵니다.','muted'))
        apply_design(self);self.reload()
    def reload(self):
        previous=self.mapping[self.list.currentRow()] if 0<=self.list.currentRow()<len(self.mapping) else None
        q=self.query.text().strip();kind=self.kind.currentText() if self.kind.currentIndex() else ''
        self.mapping=[i for i,v in enumerate(self.rows) if self.start.date().toString(Qt.DateFormat.ISODate)<=v['date']<=self.end.date().toString(Qt.DateFormat.ISODate) and (not kind or v['kind']==kind) and (not q or q in v['place'] or q in v['memo'])]
        self.list.blockSignals(True);self.list.setRowCount(len(self.mapping))
        for row_idx,index in enumerate(self.mapping):
            v=self.rows[index];values=[v['date'],v['company'],v['place'],v['kind'],v['pallet']+' · '+v['size'],v['quantity'],v['memo'],v['state']]
            for col,value in enumerate(values):
                item=QTableWidgetItem(value);item.setToolTip(value);item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if col==5 else Qt.AlignmentFlag.AlignLeft));self.list.setItem(row_idx,col,item)
        if self.mapping:self.list.setCurrentCell(self.mapping.index(previous) if previous in self.mapping else 0,0)
        self.list.blockSignals(False);self.empty.setVisible(not self.mapping)
        self.count.setText(str(len(self.mapping))+'건 · 수량은 각 기록별 표시');self.selection()
    def selected(self):return self.mapping[self.list.currentRow()] if 0<=self.list.currentRow()<len(self.mapping) else None
    def selection(self,*_):
        i=self.selected();v=self.rows[i] if i is not None else None
        self.edit_button.setEnabled(bool(v and v['state']!='취소'));self.cancel_button.setEnabled(bool(v and v['state']!='취소'));self.history_button.setEnabled(v is not None)
        self.detail.setText((v['company']+' / '+v['place']+' / '+v['pallet']+' '+v['size']+' / '+v['kind']+' '+v['quantity']+'장') if v else '선택한 기록이 없습니다.')
    def new_record(self):
        d=Editor(self)
        if d.exec() and d.saved:
            self.rows.append(d.saved);self.history.append(('출납 등록',deepcopy(d.saved)));self.reload();self.status.setText('출납 기록을 반영했습니다. (메모리 시연) 잔량·다른 업무 완료는 변경하지 않습니다.')
        d.deleteLater()
    def edit_record(self):
        i=self.selected()
        if i is None:return
        old=deepcopy(self.rows[i]);d=Editor(self,old)
        if d.exec() and d.saved:self.history.append(('정정 전',old));self.rows[i]=d.saved;self.reload()
        d.deleteLater()
    def cancel_record(self):
        i=self.selected()
        if i is None:return
        d=Prompt(self,'출납 기록 취소','이 기록만 취소하고 이전 값과 이력을 보존할까요?',(('계속 편집','cancel'),('기록 취소','confirm')))
        why=line_edit(placeholder='취소 사유를 입력하세요');d.add_content(why)
        def enabled():d.buttons['confirm'].setEnabled(bool(why.text().strip()))
        why.textChanged.connect(enabled);enabled()
        if d.exec() and d.choice=='confirm':self.history.append(('취소 전',deepcopy(self.rows[i])));self.rows[i]=dict(self.rows[i],state='취소',reason=why.text());self.reload()
        d.deleteLater()
    def show_history(self):
        self.note('기록 이력','이 시제품에서는 이전 값·정정/취소 사유를 메모리로 보존합니다.\n실제 기존 이력을 변경하거나 삭제하지 않습니다.')
    def legacy(self):
        self.note('기존 기록 보존','기존 장부·기초·조정·출납·원본·이력은 그대로 보존하는 설계입니다.\n새 출납 기록에 합치거나 잔량으로 환산하지 않습니다.\n이 버튼은 조회 진입점 시연이며 실제 DB는 열지 않습니다.')
    def note(self,title,body):
        d=Prompt(self,title,body,(('닫기','cancel'),));d.exec();d.deleteLater()

def main():
    sys.addaudithook(guard);app=QApplication(sys.argv);w=Preview();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())

"""Catalog workflow preview. Synthetic memory only; no product or DB imports."""
from copy import deepcopy
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))

from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QDialog,QVBoxLayout,
    QFormLayout,QGridLayout,QComboBox,QTabBar,QTableWidgetItem,QCheckBox,QSplitter)
from uni_ui.design import apply_design,label,button,line_edit,multiline_edit,row,scroll,table,Prompt


def guard(event,args):
    if event=='sqlite3.connect' or event in ('socket.connect','socket.connect_ex','socket.bind','socket.sendto','socket.getaddrinfo'):
        raise RuntimeError('This preview uses synthetic memory, never databases or network')


PRODUCTS=[dict(name='합성 종이컵 A',spec='6.5온스',box_units='500',unit='박스',loading='72',
    pallet_kind='종류 확인 필요',pallet_size='',loading_note='72박스/판 · 합성 확인 예시',
    label_type='속라벨',slots='10',per_line='25',formtec='합성 파일 이름 예시',memo='',active=True),
    dict(name='합성 상조용품 B',spec='190g 무지',box_units='',unit='박스',loading='',
    pallet_kind='',pallet_size='',loading_note='원래 적재 문구 · 기준 미확인',
    label_type='박스 라벨',slots='',per_line='',formtec='',memo='미정은 임의 숫자로 채우지 않음',active=True)]
CUSTOMERS=['합성 거래처 A · 000-00-00000','합성 거래처 B · 111-11-11111']
CAPTIONS={'name':'제품명','spec':'규격','box_units':'박스당 제품 수량','unit':'단위',
    'loading':'확인한 1판당 박스 수','pallet_kind':'파레트 종류','pallet_size':'파레트 규격',
    'loading_note':'적재 기준 원래 문구','label_type':'라벨 종류','slots':'칸 수',
    'per_line':'한 줄당 제품 수량','formtec':'폼텍9 파일 이름','memo':'비고'}
GROUPS=(('제품 기본 정보',('name','spec','box_units','unit')),
    ('적재 기준 · 준비 계산용',('loading_note','loading','pallet_kind','pallet_size')),
    ('라벨 정보 · 계산/파일 실행 미연결',('label_type','slots','per_line','formtec')),('비고',('memo',)))


def ask(parent,title,body,action='변경 버리기',cancel='취소'):
    d=Prompt(parent,title,body,((cancel,'cancel'),(action,'confirm')));d.exec()
    return d.choice=='confirm'


class MemoryCatalog:
    def __init__(self):
        self.products=deepcopy(PRODUCTS)
        self.prices=[dict(customer=CUSTOMERS[0],product=0,amount='15,000',tax='미확인',note='합성 현재 단가',active=True)]
        self.history=[];self.fail_next=False

    def save(self,kind,index,values):
        if self.fail_next:self.fail_next=False;raise OSError('합성 저장 실패')
        target=self.products if kind=='products' else self.prices
        before=deepcopy(target[index]) if index is not None else None
        candidate=deepcopy(values)
        if index is None:target.append(candidate);index=len(target)-1
        else:target[index]=candidate
        self.history.append(dict(kind=kind,index=index,before=before,after=deepcopy(candidate)))
        return index


class Editor(QDialog):
    def __init__(self,model,kind,index=None,parent=None):
        super().__init__(parent);self.model=model;self.kind=kind;self.index=index;self.saved=None
        self.setWindowTitle('제품 등록·수정' if kind=='products' else '현재 단가 입력·수정')
        self.resize(880,800);self.setMinimumSize(580,420)
        source=(model.products if kind=='products' else model.prices)
        self.record=deepcopy(source[index]) if index is not None else (
            dict.fromkeys(CAPTIONS,'')|{'active':True} if kind=='products' else
            dict(customer='',product=-1,amount='',tax='미확인',note='',active=True))
        outer=QVBoxLayout(self);outer.setSpacing(16);outer.addWidget(label(self.windowTitle(),'section'))
        self.notice=label('UI 시제품 · 입력은 실행 중 메모리에만 보관합니다. 실제 Excel·DB 저장은 미연결입니다.','muted')
        outer.addWidget(self.notice);body=QWidget();form=QVBoxLayout(body);form.setSpacing(24);self.inputs={}
        if kind=='products':
            for heading,keys in GROUPS:
                group=QWidget();layout=QFormLayout(group);layout.setSpacing(16)
                for key in keys:
                    self.inputs[key]=line_edit(self.record[key]);layout.addRow(CAPTIONS[key],self.inputs[key])
                if heading.startswith('라벨'):
                    self.fold=button('라벨 정보 펼치기')
                    self.label_group=group
                    self.fold.clicked.connect(lambda:self.label_group.setVisible(not self.label_group.isVisible()))
                    form.addWidget(self.fold);group.hide()
                else:form.addWidget(label(heading,'section'))
                form.addWidget(group)
            form.addWidget(label('적재 기준은 실제 파레트 출고 수량·전표 완료와 별개입니다.','muted'))
        else:
            group=QWidget();layout=QFormLayout(group);layout.setSpacing(16)
            for key,caption,values in (
                ('customer','거래처',['선택',*CUSTOMERS]),
                ('product','제품 · 규격',['선택',*[p['name']+' / '+(p['spec'] or '규격 미정') for p in model.products]]),
                ('tax','세금 포함 여부',['미확인','별도','포함'])):
                control=QComboBox();control.addItems(values)
                control.setCurrentIndex(self.record['product']+1 if key=='product' else max(0,control.findText(self.record[key])))
                self.inputs[key]=control;layout.addRow(caption,control)
            self.inputs['amount']=line_edit(self.record['amount']);layout.addRow('박스당 단가 (원)',self.inputs['amount'])
            self.inputs['note']=line_edit(self.record['note']);layout.addRow('근거 · 비고',self.inputs['note'])
            form.addWidget(group)
            form.addWidget(label('현재 단가를 직접 관리합니다. 과거 출고의 당시 단가를 자동 변경하지 않습니다.','muted'))
            form.addWidget(label('세금 여부 미확인은 그대로 보관합니다. 부가세율·세액·청구 합계를 만들지 않습니다.','muted'))
        self.active=QCheckBox('사용 중');self.active.setChecked(self.record['active']);form.addWidget(self.active);form.addStretch()
        outer.addWidget(scroll(body),1)
        self.save_button=button('저장 (시연)',self.save,primary=True,icon_name='save')
        self.cancel=button('취소',self.reject,icon_name='x');outer.addWidget(row(self.cancel,self.save_button))
        self.initial=self.value();apply_design(self)

    def value(self):
        result={}
        for key,control in self.inputs.items():
            result[key]=control.currentIndex()-1 if key=='product' else (control.currentText() if control.currentIndex()>0 or key=='tax' else '') if isinstance(control,QComboBox) else control.text()
        result['active']=self.active.isChecked();return result

    def save(self):
        values=self.value()
        content=any(str(v).strip() for k,v in values.items() if k not in ('active','tax','product')) or (self.kind=='prices' and values['product']>=0)
        if not content:self.notice.setText('저장할 내용을 입력해 주세요. 빈 자료는 등록하지 않았습니다.');return
        try:self.saved=self.model.save(self.kind,self.index,values)
        except OSError:
            self.notice.setText('저장하지 못했습니다. 입력과 기존 자료를 유지합니다. 다시 시도할 수 있습니다.');return
        self.accept()

    def reject(self):
        if self.value()!=self.initial and not ask(self,'미저장 입력','저장하지 않은 입력을 버리고 닫을까요?','변경 버리기','계속 편집'):return
        super().reject()


class ImportReview(QDialog):
    """Explicit row decisions from a synthetic cell matrix; no workbook parser."""
    def __init__(self,model,parent=None):
        super().__init__(parent);self.model=model;self.setWindowTitle('xlsx 가져오기 · 검수 시안');self.resize(1500,900)
        outer=QVBoxLayout(self);outer.addWidget(label('엑셀 가져오기 검수','title'))
        outer.addWidget(label('합성_제품단가.xlsx · 실제 파일 읽기/저장 미연결 · 수식 실행·공란 채우기·자동 병합 없음','muted'))
        self.sheet=QComboBox();self.sheet.addItem('합성 제품표 (시연 1시트)')
        self.header=QComboBox();self.header.addItem('제목 행: 1행 (합성 예시)')
        outer.addWidget(row(label('시트'),self.sheet,self.header))
        self.mappings={};mapping=QWidget();form=QGridLayout(mapping);form.setHorizontalSpacing(24);form.setVerticalSpacing(8)
        for i,name in enumerate(('제품명','규격','박스당 수량','적재 박스 수','거래처','박스당 단가')):
            box=QComboBox();box.addItems(['미연결','A열','B열','C열','D열','E열','F열'])
            self.mappings[name]=box;form.addWidget(label(name),i//3*2,i%3);form.addWidget(box,i//3*2+1,i%3);form.setColumnStretch(i%3,1)
        outer.addWidget(scroll(mapping),1)
        data=[['2','합성 종이컵 A','6.5온스','500','72','15,000','같은 이름·규격 후보 · 대상 직접 선택'],
            ['3','합성 새 제품 C','','500','','16,000','규격·적재 미정 · 임시 후보'],
            ['4','','190g 무지','','','','합쳐진 셀/공란 · 자동 채우기 안 함'],
            ['5','합성 제품 D','','=100+20','','','수식 원문 · 자동 계산 안 함']]
        self.grid=table(('원래 행','제품명 원문','규격 원문','박스당 수량','적재 박스 수','단가 원문','확인 사항'),data)
        outer.addWidget(self.grid,2)
        self.target=QComboBox();self.target.addItems(['대상 미선택','새 임시 제품으로 추가','기존 합성 종이컵 A (직접 선택)'])
        self.confirmed=QCheckBox('선택 행과 변경 전후를 확인했습니다')
        outer.addWidget(row(label('선택 행 반영 대상'),self.target,self.confirmed))
        self.comparison=multiline_edit('행을 선택하고 열·대상을 직접 연결하세요. 저장 전에 기존 값과 후보를 비교합니다.',read_only=True)
        outer.addWidget(self.comparison,1)
        self.notice=label('선택 없음 · 반영 가능 0행 · 표시 행 수와 반영 행 수는 별개입니다.','muted');outer.addWidget(self.notice)
        self.apply=button('선택 행 반영 (시연)',self.apply_row,primary=True);self.apply.setEnabled(False)
        outer.addWidget(row(button('취소',self.reject),self.apply))
        self.grid.currentCellChanged.connect(self.refresh);self.target.currentIndexChanged.connect(self.refresh)
        self.confirmed.toggled.connect(self.refresh)
        for c in self.mappings.values():c.currentIndexChanged.connect(self.refresh)
        self.applied_rows=set();self.refresh();apply_design(self)

    def refresh(self,*_):
        index=self.grid.currentRow();target=self.target.currentIndex()
        mapped=self.mappings['제품명'].currentText()=='A열' and self.mappings['규격'].currentText()=='B열'
        allowed=index==0 and mapped and target>0 and self.confirmed.isChecked() and index not in self.applied_rows
        self.apply.setEnabled(allowed)
        before='미등록' if target==1 else self.model.products[0]['name']+' / '+self.model.products[0]['spec'] if target==2 else '대상 미선택'
        self.comparison.setPlainText('변경 전: '+before+'\n후보 원문: '+('합성 종이컵 A / 6.5온스 / 500 / 72' if index==0 else '검수/입력 확인 필요')+'\n같은 이름만으로 연결하지 않습니다. 명시적으로 선택한 행만 반영합니다.\n이번 시연은 2행·A열 제품명/B열 규격의 연결만 반영할 수 있습니다. 전체 매핑/행 검수는 승인 후 개발합니다.')
        self.notice.setText(('반영 가능 1행' if allowed else '반영 가능 0행')+' · 원래 파일은 변경하지 않습니다. 합성 메모리 시연입니다.')

    def apply_row(self):
        if not self.apply.isEnabled():return
        if not ask(self,'선택 행 반영','선택한 합성 2행의 제품 후보를 현재 시제품에만 반영할까요?','입력 반영'):return
        index=self.grid.currentRow();values=deepcopy(PRODUCTS[0]);values['memo']='합성.xlsx / 합성 제품표 / 2행 · 직접 검수'
        try:self.model.save('products',0 if self.target.currentIndex()==2 else None,values)
        except OSError:
            self.notice.setText('반영하지 못했습니다. 선택과 입력·기존 자료를 유지합니다. 다시 시도할 수 있습니다.');return
        self.applied_rows.add(index);self.confirmed.setChecked(False);self.refresh()


class Workspace(QWidget):
    def __init__(self):
        super().__init__();self.model=MemoryCatalog();self.editor=None;self.current=0;self.filtered=[]
        outer=QVBoxLayout(self);outer.setContentsMargins(32,24,32,24);outer.setSpacing(16)
        outer.addWidget(label('제품 · 적재 기준 · 거래처별 단가','title'))
        outer.addWidget(label('2번 보완 UI · 합성 자료 · 실제 DB/출고/백업/라벨 기능은 연결하지 않았습니다.','muted'))
        self.tabs=QTabBar();self.tabs.addTab('제품 · 규격 · 적재 기준');self.tabs.addTab('거래처별 현재 단가');self.tabs.setExpanding(False);outer.addWidget(self.tabs)
        self.query=line_edit(placeholder='현재 목록의 제품명 · 규격 · 거래처 검색')
        self.add=button('제품 등록',lambda:self.edit(None),primary=True,icon_name='plus')
        self.import_button=button('xlsx 가져오기 검수 시안',self.import_preview)
        outer.addWidget(row(self.query,self.add,self.import_button))
        split=QSplitter(Qt.Orientation.Horizontal);self.grid=table(('제품명','규격','박스당 수량','적재 기준'),[])
        self.detail=multiline_edit(read_only=True);split.addWidget(self.grid);split.addWidget(self.detail);split.setStretchFactor(0,3);split.setStretchFactor(1,2);outer.addWidget(split,1)
        self.edit_button=button('수정',lambda:self.edit(self.selected()),icon_name='pencil')
        self.toggle_button=button('사용 중지 / 다시 사용',self.toggle)
        self.history_button=button('변경 이력 (시연)',self.history,icon_name='history')
        outer.addWidget(row(self.edit_button,self.toggle_button,self.history_button))
        outer.addWidget(label('현재 단가와 출고 당시 값 분리 · 실제 출고에 자동 반영하지 않습니다.','muted'))
        self.tabs.currentChanged.connect(self.switch);self.query.textChanged.connect(self.refresh);self.grid.currentCellChanged.connect(self.select)
        apply_design(self);self.refresh()

    def selected(self):
        row=self.grid.currentRow();return self.filtered[row] if 0<=row<len(self.filtered) else None

    def switch(self,index):
        if self.editor and self.editor.isVisible():
            with QSignalBlocker(self.tabs):self.tabs.setCurrentIndex(self.current)
            return
        self.current=index;self.query.clear();self.refresh()

    def refresh(self,*_):
        price=self.current==1;self.add.setText('현재 단가 입력' if price else '제품 등록')
        headers=('거래처','제품 · 규격','박스당 단가 (원)','세금 여부') if price else ('제품명','규격','박스당 수량','적재 기준')
        self.grid.blockSignals(True);self.grid.clearContents();self.grid.setHorizontalHeaderLabels(headers)
        self.filtered=[];rows=[]
        for index,item in enumerate(self.model.prices if price else self.model.products):
            if price:
                p=self.model.products[item['product']] if item['product']>=0 else dict(name='제품 미선택',spec='')
                values=(item['customer'],p['name']+' / '+p['spec'],item['amount'] or '미입력',item['tax'])
            else:values=(item['name'] or '이름 미입력 · 임시',item['spec'] or '미정',item['box_units'] or '미정',(item['loading']+'박스/판') if item['loading'] else '확인 필요')
            if self.query.text() not in ' '.join(values):continue
            self.filtered.append(index);rows.append(values)
        self.grid.setRowCount(len(rows))
        for i,values in enumerate(rows):
            for j,value in enumerate(values):
                cell=QTableWidgetItem(value);cell.setToolTip(value)
                if j==2:cell.setTextAlignment(Qt.AlignmentFlag.AlignRight|Qt.AlignmentFlag.AlignVCenter)
                self.grid.setItem(i,j,cell)
        self.grid.setCurrentCell(-1,-1)
        if rows:self.grid.setCurrentCell(0,0);self.grid.selectRow(0)
        self.grid.blockSignals(False);self.select()

    def select(self,*_):
        index=self.selected()
        for control in (self.edit_button,self.toggle_button):control.setEnabled(index is not None)
        if index is None:self.detail.setPlainText('조회된 내용이 없습니다.');return
        item=(self.model.products if self.current==0 else self.model.prices)[index]
        if self.current==0:
            lines=[CAPTIONS[k]+': '+(item[k] or '미확인') for k in CAPTIONS]
            lines+=['적재 수량은 준비 기준이며 실제 파레트 출고/전표 마감과 별개입니다.']
        else:lines=['거래처: '+item['customer'],'현재 박스당 단가: '+(item['amount'] or '미입력')+'원','세금 포함 여부: '+item['tax'],'출고에 저장된 당시 단가와 수기 요청문은 바꾸지 않습니다.','근거: '+item['note']]
        self.detail.setPlainText('\n\n'.join(lines)+('\n\n사용 중' if item['active'] else '\n\n사용 중지'))

    def edit(self,index):
        if self.editor is not None:return
        self.editor=Editor(self.model,'products' if self.current==0 else 'prices',index,self)
        try:self.editor.exec()
        finally:self.editor.deleteLater();self.editor=None;self.refresh()

    def toggle(self):
        index=self.selected()
        if index is None:return
        source=self.model.products if self.current==0 else self.model.prices;item=deepcopy(source[index])
        if not ask(self,'사용 상태 변경','선택한 합성 자료의 사용 상태를 변경할까요?','변경'):return
        item['active']=not item['active'];self.model.save('products' if self.current==0 else 'prices',index,item);self.refresh()

    def history(self):
        d=Prompt(self,'변경 이력 (시연)','이번 시제품의 명시적 저장 '+str(len(self.model.history))+'건\n실제 저장 이력과 재실행 보존은 승인 후 연결합니다.',(('닫기','close'),));d.exec()

    def import_preview(self):
        d=ImportReview(self.model,self);d.exec();d.deleteLater();self.refresh()


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.page=Workspace();self.setCentralWidget(self.page)

    def closeEvent(self,event):
        if self.page.editor is not None and self.page.editor.isVisible():
            self.page.editor.reject()
            if self.page.editor.isVisible():event.ignore();return
        event.accept()


def main():
    sys.addaudithook(guard);app=QApplication([]);window=PreviewWindow();page=window.page
    window.setWindowTitle('업무돌이 · 제품/단가 UI 검토 · 합성 메모리');window.resize(1920,1009)
    if '--capture' in sys.argv:
        target=ROOT/'output/catalog-step2-v1';target.mkdir(parents=True,exist_ok=True);window.show();app.processEvents()
        window.grab().save(str(target/'products.png'))
        editor=Editor(page.model,'products',0,page);editor.show();app.processEvents();editor.grab().save(str(target/'product-form.png'));editor.done(0)
        page.tabs.setCurrentIndex(1);app.processEvents();window.grab().save(str(target/'prices.png'))
        editor=Editor(page.model,'prices',0,page);editor.show();app.processEvents();editor.grab().save(str(target/'price-form.png'));editor.done(0)
        review=ImportReview(page.model,page);review.show();app.processEvents();review.grab().save(str(target/'xlsx-review.png'))
        review.grid.setCurrentCell(0,0);review.mappings['제품명'].setCurrentIndex(1);review.mappings['규격'].setCurrentIndex(2);review.target.setCurrentIndex(2);review.confirmed.setChecked(True)
        app.processEvents();review.grab().save(str(target/'xlsx-review-ready.png'))
        review.grid.setCurrentCell(3,0);review.grid.scrollToItem(review.grid.item(3,0));app.processEvents();review.grab().save(str(target/'xlsx-review-formula.png'));review.done(0)
        window.resize(960,650);app.processEvents();window.grab().save(str(target/'narrow.png'));window.close();return 0
    window.showMaximized();return app.exec()


if __name__=='__main__':raise SystemExit(main())

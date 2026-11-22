"""Isolated AJ/KPP UI proposal. Synthetic memory only; no product or SQL access."""
from copy import deepcopy
from datetime import date
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
sys.path.insert(0,str(ROOT/'prototypes/workdori-pallet-step5'))
from PySide6.QtCore import Qt,QSignalBlocker
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QDialog,QVBoxLayout,QHBoxLayout,
    QFormLayout,QComboBox,QTabWidget,QTableWidgetItem,QHeaderView,QSplitter,QCheckBox)
from uni_ui.design import apply_design,label,button,line_edit,multiline_edit,panel,row,scroll,table,date_edit,Prompt
from uni_ui.design.assets import read_resource
from pallet_ui.editor import GROUPS
from pallet_ui.pages import AJRowDelegate
from model import PreviewState,DAY,KINDS,ProposalError


def guard(event,args):
    if event=='sqlite3.connect' or event.startswith(('socket.','winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise PermissionError('UI proposal cannot access DB/network or change system settings')


def dialog_style(widget):
    widget.setProperty('uniDesignDialogRoot',True);apply_design(widget)


def confirm(parent,title,text,action='저장'):
    d=Prompt(parent,title,text,(('계속 편집','cancel'),(action,'confirm')));d.exec();return d.choice=='confirm'


def populate(view,values,numeric=()):
    view.setRowCount(len(values))
    for r,values in enumerate(values):
        for c,value in enumerate(values):
            item=QTableWidgetItem(str(value));item.setToolTip(str(value))
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            view.setItem(r,c,item)


class SourcePicker(QDialog):
    def __init__(self,account,parent=None,*,proof=False):
        super().__init__(parent);self.account=account;self.proof=proof;self.chosen=None;self.resize(1120,650)
        layout=QVBoxLayout(self);layout.setContentsMargins(24,24,24,24);layout.setSpacing(16)
        layout.addWidget(label('기존 출고와 연결 · 현재 기록에만 적용','title'))
        layout.addWidget(label('같은 업체·거래처·장소의 후보를 직접 선택합니다. 요청서·OCR·준비 수량을 실제 이동 수량으로 확정하지 않습니다.','muted'))
        self.list=table(['출고 · 증빙 파일' if proof else '선택 대상','거래처 · 장소','요청/준비 수량','실제 이동'],[])
        self.rows=[('합성 출고 A-001','합성 거래처 A · 사천 물류센터','12판 · 준비값','미확인')] if account=='a' else [('합성 출고 A-002','합성 거래처 A · 청주 납품지','4판 · 준비값','미확인')] if account=='b' else []
        if proof:self.rows=[(v[0]+'\n합성_파레트전표.png',*v[1:]) for v in self.rows]
        populate(self.list,self.rows);layout.addWidget(self.list,1)
        self.notice=label('연결할 출고를 직접 선택해 주세요.','muted');layout.addWidget(self.notice)
        self.apply=button('현재 기록에만 연결',self.take,primary=True,enabled=False,icon_name='check')
        layout.addWidget(row(button('취소',self.reject),self.apply))
        self.list.currentCellChanged.connect(self.selection);self.list.clearSelection();self.list.setCurrentCell(-1,-1);dialog_style(self)

    def selection(self,*_):
        n=self.list.currentRow();self.apply.setEnabled(n>=0)
        self.notice.setText('연결 근거만 편집 사본에 반영합니다. 실제 이동 수량은 직접 입력하며 마지막 기록 저장은 별도입니다.' if n>=0 else '연결할 출고를 직접 선택해 주세요.')

    def take(self):
        if self.list.currentRow()<0:return
        self.chosen=dict(title=self.rows[self.list.currentRow()][0],account=self.account,prepared=self.rows[self.list.currentRow()][2])
        if self.proof:self.chosen['file_name']='합성_파레트전표.png'
        self.accept()


class MovementEditor(QDialog):
    def __init__(self,state,parent=None,*,kind='out',account='a',replace_id=None):
        super().__init__(parent);self.state=state;self.saved=False;self.replace_id=replace_id;self.source=None;self.resize(1380,900)
        outer=QVBoxLayout(self);outer.setContentsMargins(24,24,24,24);outer.setSpacing(16)
        outer.addWidget(label('KPP '+('기록 정정' if replace_id else '기초·출고·회수·조정 입력'),'title'))
        outer.addWidget(label('실제 확인한 이동만 기록합니다. 출고 문서의 준비 수량·AJ 전표·기존 체크리스트는 자동 변경하지 않습니다.','muted'))
        content=QWidget();columns=QHBoxLayout(content);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        left,form=panel('기록할 범위와 수량');right,impact=panel('반영 전 영향 확인');columns.addWidget(left,3);columns.addWidget(right,2)
        form.addWidget(label('합성 우리 업체 A / 합성 거래처 A\nKPP · 플라스틱 · 1100×1100','section'))
        self.account=QComboBox();self.account.setMinimumHeight(48)
        for key in ('a','b','c'):self.account.addItem(state.accounts[key]['place'],key)
        self.account.setCurrentIndex(self.account.findData(account));self.account.setEnabled(replace_id is None)
        self.kind=QComboBox();self.kind.setMinimumHeight(48)
        for key,title in KINDS.items():self.kind.addItem(title,key)
        self.kind.setCurrentIndex(self.kind.findData(kind));self.kind.setEnabled(replace_id is None)
        self.day=date_edit(date(2026,11,1) if kind=='opening' else date.fromisoformat(DAY))
        self.quantity=line_edit();self.quantity.setPlaceholderText('확인한 정수 · 장')
        self.sign=QComboBox();self.sign.setMinimumHeight(48);self.sign.addItem('증가 (+)',1);self.sign.addItem('감소 (−)',-1)
        self.note=multiline_edit();self.note.setPlaceholderText('기록 근거 또는 조정 사유');self.note.setFixedHeight(112)
        fields=QFormLayout();fields.setSpacing(16)
        for caption,control in (('납품 장소',self.account),('기록 구분',self.kind),('기준일',self.day),('수량 (장)',self.quantity),('조정 방향',self.sign),('근거·사유',self.note)):fields.addRow(caption,control)
        form.addLayout(fields)
        self.link=label('출고 연결 없음 · 독립 회수/조정도 가능','muted')
        form.addWidget(self.link);form.addWidget(button('기존 출고 선택',self.pick,icon_name='search'));form.addStretch()
        self.before=label('','title');self.after=label('','title');self.message=label('','muted')
        impact.addWidget(label('해당 장소 · 선택 날짜 종료 시점','muted'));impact.addWidget(self.before)
        impact.addWidget(label('이번 입력 후','section'));impact.addWidget(self.after);impact.addWidget(self.message)
        impact.addWidget(label('확인된 정책\n• 다른 업체·종류·규격과 합산 안 함\n• 기초 미등록은 0이 아님\n• 소급 입력은 이후 모든 날짜를 검사\n• 어느 날짜든 음수가 되면 저장 차단','muted'));impact.addStretch()
        if replace_id:
            e=next(e for e in state.events if e['id']==replace_id)
            self.quantity.setText(str(abs(e['quantity'])));self.day.setDate(date.fromisoformat(e['day']));self.note.setPlainText(e['note'])
            self.sign.setCurrentIndex(0 if e['quantity']>=0 else 1)
        outer.addWidget(scroll(content),1)
        self.dirty_label=label('메모리 시제품 · 실제 DB에 저장하지 않습니다.','muted');outer.addWidget(self.dirty_label)
        self.save=button('저장',self.save_record,primary=True,icon_name='save')
        outer.addWidget(row(label('기록 저장은 실제 배송·증빙·전표 마감 완료와 별개입니다.','muted'),button('취소',self.reject),self.save))
        self.initial=self.values()
        for c in (self.account,self.kind,self.sign):c.currentIndexChanged.connect(self.refresh)
        self.quantity.textChanged.connect(self.refresh);self.note.textChanged.connect(self.refresh);self.day.dateChanged.connect(self.refresh)
        dialog_style(self);self.refresh()

    def values(self):return self.account.currentData(),self.day.date().toString('yyyy-MM-dd'),self.kind.currentData(),self.quantity.text(),self.sign.currentData(),self.note.toPlainText(),deepcopy(self.source)
    @property
    def dirty(self):return self.values()!=self.initial
    def proposal(self):
        account,day,kind,qty,sign,note,_=self.values();return self.state.prepare(account,day,kind,qty,sign,note,replace_id=self.replace_id)
    def refresh(self,*_):
        account,day,kind,qty,sign,note,_=self.values();old=self.state.totals(account,day)['balance']
        self.before.setText('기초 미등록 · 미확인' if old is None else str(old)+'장')
        self.sign.setEnabled(kind=='adjust')
        try:
            _,events=self.proposal();n=self.state.totals(account,day,events)['balance'];self.after.setText(str(n)+'장')
            self.message.setText('이후 날짜까지 음수 없음 · 저장 가능\n저장을 누르면 확인창을 거쳐 현재 기록만 메모리에 반영합니다.');self.save.setEnabled(True)
            self.message.setStyleSheet('QLabel { color:#087443; background:#DDF7E9; padding:16px; border-radius:8px; }')
        except (ProposalError,ValueError) as exc:
            self.after.setText('저장 불가');self.message.setText(str(exc));self.save.setEnabled(False)
            color,bg=('#B42318','#FEE4E2') if '음수' in str(exc) else ('#9A5700','#FFF0C2')
            self.message.setStyleSheet('QLabel { color:'+color+'; background:'+bg+'; padding:16px; border-radius:8px; }')
        self.dirty_label.setText('미저장 변경 있음 · 화면 이탈 시 보호' if self.dirty else '메모리 시제품 · 실제 DB에 저장하지 않습니다.')
    def pick(self):
        d=SourcePicker(self.account.currentData(),self)
        if d.exec()==QDialog.DialogCode.Accepted:
            self.source=d.chosen;self.link.setText(d.chosen['title']+' 연결 후보 · 입력 수량 유지');self.refresh()
    def save_record(self):
        try:event,_=self.proposal()
        except (ProposalError,ValueError):self.refresh();return
        if not confirm(self,'KPP 기록 저장 확인',self.state.accounts[event['account']]['place']+' / '+KINDS[event['kind']]+' '+str(event['quantity'])+'장\n현재 기록에만 반영하며 원본·다른 출고·증빙 완료는 바꾸지 않습니다.'):return
        account,day,kind,qty,sign,note,_=self.values()
        try:saved=self.state.save(account,day,kind,qty,sign,note,replace_id=self.replace_id)
        except ProposalError as exc:self.message.setText(str(exc));return
        saved['source']=deepcopy(self.source)
        self.saved=True;self.initial=self.values();self.accept()
    def reject(self):
        if self.dirty and not confirm(self,'저장하지 않은 변경','입력한 수량·근거·선택한 연결이 있습니다. 계속 편집하거나 변경을 버릴 수 있습니다.','변경 버리기'):return
        super().reject()


class KPPPage(QWidget):
    def __init__(self,state):
        super().__init__();self.state=state;self.last_editor=None
        layout=QVBoxLayout(self);layout.setContentsMargins(24,16,24,16);layout.setSpacing(16)
        self.company=QComboBox();self.company.addItems(['합성 우리 업체 A','합성 우리 업체 B']);self.company.setMinimumHeight(48)
        self.customer=QComboBox();self.customer.addItem('합성 거래처 A');self.customer.setMinimumHeight(48)
        self.size=QComboBox();self.size.addItems(['1100×1100','1200×1000']);self.size.setMinimumHeight(48)
        self.day=date_edit(date.fromisoformat(DAY));self.day.setMinimumWidth(200)
        self.opening=button('기초 잔량',self.open_baseline,icon_name='pencil')
        self.record=button('출고·회수·조정 기록',lambda:self.open_editor('out',self.selected_account()),primary=True,icon_name='plus')
        for b in (self.opening,self.record):b.setToolTip('현재 폼 시연은 합성 우리 업체 A / 1100×1100 범위입니다. 다른 범위의 실제 등록을 막는 업무 규칙이 아닙니다.')
        def field(title,control):
            wrap=QWidget();box=QVBoxLayout(wrap);box.setContentsMargins(0,0,0,0);box.setSpacing(8);box.addWidget(label(title,'muted'));box.addWidget(control);return wrap
        layout.addWidget(row(field('우리 업체',self.company),field('거래처',self.customer),field('파레트 규격',self.size),field('마감 기준일',self.day),field('기초를 확인할 때',self.opening),field('실제 이동을 기록할 때',self.record)))
        layout.addWidget(label('KPP · 플라스틱 | 거래처에 남아 있는 수량 · 선택 날짜 종료 시점 기준','section'))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        left=QWidget();side=QVBoxLayout(left);side.setContentsMargins(0,0,0,0);side.setSpacing(16);left.setFixedWidth(360)
        for title in ('거래처 확인된 잔량 소계','사천 물류센터','청주 납품지'):
            card,box=panel(title);n=label('','title');t=label('','muted');box.addWidget(n);box.addWidget(t);side.addWidget(card)
            if title.startswith('거래처'):self.total=n;self.total_note=t
            else:
                if not hasattr(self,'place_cards'):self.place_cards=[]
                self.place_cards.append((title,n,t))
        self.unknown=label('','muted');side.addWidget(self.unknown);side.addStretch();columns.addWidget(left)
        right=QWidget();area=QVBoxLayout(right);area.setContentsMargins(0,0,0,0);area.setSpacing(16)
        self.tabs=QTabWidget();self.tables=[]
        for title,heads in (('장소별 잔량',['납품 장소','기초','출고 (+)','회수 (−)','조정 (±)','마감 잔량']),('출고 내역',['일자','납품 장소','수량','출고 연결·근거']),('회수 내역',['일자','납품 장소','수량','회수 근거']),('수량 조정 이력',['일자','납품 장소','증감','사유'])):
            view=table(heads,[],numeric_columns=(1,2,3,4,5) if len(heads)==6 else (2,));self.tables.append(view);self.tabs.addTab(view,title)
        area.addWidget(self.tabs,1)
        self.detail=label('','muted');area.addWidget(self.detail)
        self.correct=button('선택 기록 정정',self.revise_selected,enabled=False,icon_name='pencil');area.addWidget(self.correct)
        self.warning=label('','muted');area.addWidget(self.warning);columns.addWidget(right,1);layout.addWidget(body,1)
        for c in (self.company,self.size):c.currentIndexChanged.connect(self.refresh)
        self.day.dateChanged.connect(self.refresh);self.tables[0].currentCellChanged.connect(self.selection)
        self.tabs.currentChanged.connect(self.correction_state)
        for view in self.tables[1:]:view.currentCellChanged.connect(self.correction_state)
        self.event_rows={};self.refresh()
    def refresh(self,*_):
        company=self.company.currentText();size=self.size.currentText();day=self.day.date().toString('yyyy-MM-dd')
        s=self.state.summary(company,size,day);self.total.setText(str(s['known'])+'장');self.total_note.setText('같은 업체 · KPP · 플라스틱\n'+size+' · 기초 미등록 '+str(s['unknown'])+'곳 제외')
        keys=self.state.visible_accounts(company,size);self.keys=keys;rows=[]
        for key in keys:
            t=self.state.totals(key,day);rows.append([self.state.accounts[key]['place'],*['미등록' if t[k] is None else str(t[k]) for k in ('opening','out','returned','adjust','balance')]])
        populate(self.tables[0],rows,(1,2,3,4,5))
        for place,note,body in self.place_cards:
            k=next((k for k in keys if self.state.accounts[k]['place']==place),None);v=self.state.totals(k,day)['balance'] if k else None
            note.setText(str(v)+'장' if v is not None else '미확인');body.setText('해당 장소만의 잔량' if v is not None else '이 범위의 확정 잔량 없음')
        for index,(view,kind) in enumerate(zip(self.tables[1:],('out','return','adjust')),1):
            events=[e for e in self.state.events if e['account'] in keys and e['kind']==kind and e['day']<=day]
            self.event_rows[index]=events
            populate(view,[[e['day'].replace('-','.'),self.state.accounts[e['account']]['place'],str(e['quantity']),e['note']] for e in events],(2,))
        self.unknown.setText('기초 미등록은 0으로 간주하지 않습니다.\n확인된 소계와 전체 확정 잔량을 구분합니다.')
        self.warning.setText('다른 업체·다른 규격은 별도 조회합니다. AJ 전표 수량과 준비 파레트는 KPP 잔량에 더하지 않습니다.')
        self.opening.setEnabled(company=='합성 우리 업체 A' and size=='1100×1100');self.record.setEnabled(self.opening.isEnabled())
        if keys:self.tables[0].selectRow(0);self.selection(0)
        else:self.detail.setText('조회된 내용이 없습니다.')
        self.correction_state()
    def selection(self,r,*_):
        if not 0<=r<len(self.keys):return
        t=self.state.totals(self.keys[r],self.day.date().toString('yyyy-MM-dd'))
        self.detail.setText(('기초 미등록 · 확인 전에는 이동 기록 저장 불가' if t['balance'] is None else '기초 '+str(t['opening'])+' + 출고 '+str(t['out'])+' − 회수 '+str(t['returned'])+' + 조정 '+str(t['adjust'])+' = '+str(t['balance'])+'장')+'\n선택만으로 잔량이나 완료 상태를 변경하지 않습니다.')
    def open_editor(self,kind,account):
        d=MovementEditor(self.state,self,kind=kind,account=account);self.last_editor=d;d.exec()
        if d.saved:self.refresh()
    def selected_account(self):
        rowindex=self.tables[0].currentRow();return self.keys[rowindex] if 0<=rowindex<len(self.keys) else 'a'
    def open_baseline(self):
        account=self.selected_account();old=next((e for e in self.state.events if e['account']==account and e['kind']=='opening'),None)
        d=MovementEditor(self.state,self,kind='opening',account=account,replace_id=old['id'] if old else None);self.last_editor=d;d.exec()
        if d.saved:self.refresh()
    def correction_state(self,*_):
        index=self.tabs.currentIndex();r=self.tables[index].currentRow()
        self.correct.setEnabled(index in self.event_rows and 0<=r<len(self.event_rows[index]) and self.opening.isEnabled())
    def revise_selected(self):
        index=self.tabs.currentIndex();r=self.tables[index].currentRow();rows=self.event_rows.get(index,[])
        if not 0<=r<len(rows):return
        old=rows[r];d=MovementEditor(self.state,self,kind=old['kind'],account=old['account'],replace_id=old['id']);self.last_editor=d;d.exec()
        if d.saved:self.refresh()


class AJForm(QDialog):
    def __init__(self,parent=None,document=None):
        super().__init__(parent);self.resize(1120,900);self.inputs={};self.document=document
        from fixtures import AJ_FORM
        values=dict(AJ_FORM)
        if document is not None:
            values['전표 번호']=document['number'];values['수량']=str(document['written']);values.update(document.get('form',{}))
        outer=QVBoxLayout(self);outer.setContentsMargins(24,24,24,24);outer.setSpacing(16)
        outer.addWidget(label('AJ 전표 등록·수정 · 기존 16개 항목 유지','title'))
        outer.addWidget(label('필수값 범위는 구현 전 승인 대상입니다. 확인되지 않은 날짜·기사·연락처를 추측해 채우지 않습니다.','muted'))
        form=QWidget();stack=QVBoxLayout(form);stack.setSpacing(24)
        from uni_ui.design import fields
        for title,captions in GROUPS:
            card,area=panel(title);box,inputs=fields([(c,values[c]) for c in captions]);self.inputs.update(inputs);area.addWidget(box);stack.addWidget(card)
        outer.addWidget(scroll(form),1);outer.addWidget(row(label('시제품 편집 · 원문/실제 이동/전표 마감 별도','muted'),button('취소',self.reject),button('저장',self.save_form,primary=True,icon_name='save')))
        self.initial=self.values();dialog_style(self)
    def values(self):return {k:v.text() for k,v in self.inputs.items()}
    def save_form(self):
        if confirm(self,'AJ 전표 저장 확인','입력한 전표 내용만 저장하는 시연입니다. 수량 검수·실제 이동 확인·전표 마감은 자동 처리하지 않습니다.'):
            if self.document is not None:self.document['form']=self.values()
            self.initial=self.values();self.accept()
    def reject(self):
        if self.values()!=self.initial and not confirm(self,'저장하지 않은 변경','AJ 전표의 입력값을 계속 편집하거나 변경을 버릴 수 있습니다.','변경 버리기'):return
        super().reject()


class AJPage(QWidget):
    def __init__(self,state):
        super().__init__();self.state=state
        outer=QVBoxLayout(self);outer.setContentsMargins(24,16,24,16);outer.setSpacing(16)
        edit=button('전표 등록·수정',lambda:AJForm(self,self.state.aj).exec(),primary=True,icon_name='plus');edit.setFixedWidth(264)
        heading=row(label('AJ 전표 · 문서와 실제 수량을 나누어 확인','section'),edit);heading.layout().setStretch(0,1);outer.addWidget(heading)
        outer.addWidget(row(line_edit(placeholder='전표번호 · 발송처 · 도착처 검색'),date_edit(date(2026,11,1)),label('~'),date_edit(date.fromisoformat(DAY))))
        body=QWidget();columns=QHBoxLayout(body);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        left,l=panel('AJ 전표 목록');right,d=panel('선택 전표 · 검수/실제 확인 분리')
        self.list=table(['전표번호 · 일자','발송처 → 도착처','기재 수량','검수 상태'],[['AJ-합성-001\n2026.11.19','합성 업체 A → 합성 물류센터','12판','수량 수정 10 → 12'],['AJ-합성-002\n2026.11.18','합성 업체 A → 합성 납품지','3판','미검수']],numeric_columns=(2,))
        self.list.verticalHeader().setDefaultSectionSize(112);l.addWidget(self.list,1);l.addWidget(label('주황 표시는 수량 수정의 기존 의미로 유지합니다.\n검수 결과로 실제 출고나 기존 전표 마감을 완료하지 않습니다.','muted'))
        previous=self.list.itemDelegate();self.list.setItemDelegate(AJRowDelegate(self.list));previous.deleteLater()
        self.original=multiline_edit('합성 AJ 전표 · 실제 원문 아님\n\n전표번호: AJ-합성-001\n발송일: 2026.11.19\n파레트: 아주파레트\n기재 수량: 12판\n발송처: 합성 업체 A\n도착처: 합성 물류센터\n\n원본·OCR 후보는 사용자가 수정한 검수값과 별도로 보관하는 설계입니다.',read_only=True);self.original.setFixedHeight(224);d.addWidget(self.original)
        self.quantity=table(['원문 기재','OCR 후보','사용자 검수','실제 이동 확인'],[],numeric_columns=(0,1,2,3));self.quantity.setFixedHeight(155);d.addWidget(self.quantity)
        self.message=label('','muted');d.addWidget(self.message)
        self.review=button('기재 수량 검수',lambda:self.confirm_quantity(False),icon_name='check')
        self.actual=button('실제 이동 수량 확인',lambda:self.confirm_quantity(True),icon_name='pencil')
        d.addWidget(row(self.review,self.actual))
        self.link=button('출고 증빙 연결 · 사본 보관',self.link_proof,icon_name='file-text');d.addWidget(self.link)
        close=button('기존 증빙·마감 열기',enabled=False);close.setToolTip('제품 미연결 시안입니다. 기존 출고 증빙/마감 절차는 변경하지 않습니다.');d.addWidget(close)
        columns.addWidget(left,11);columns.addWidget(right,9);outer.addWidget(body,1)
        self.list.currentCellChanged.connect(self.select);self.list.selectRow(0);self.refresh()
    def select(self,r,*_):
        if r in (0,1):self.state.selected_aj=r;self.refresh()
    def refresh(self):
        a=self.state.aj;populate(self.quantity,[[str(a['written'])+'판',str(a['ocr'])+'판','미검수' if a['reviewed'] is None else str(a['reviewed'])+'판','미확인' if a['actual'] is None else str(a['actual'])+'판']],(0,1,2,3))
        self.original.setPlainText('합성 AJ 전표 · 실제 원문 아님\n\n전표번호: '+a['number']+'\n발송일: 2026.11.19\n파레트: 아주파레트\n기재 수량: '+str(a['written'])+'판\n발송처: 합성 업체 A\n도착처: 합성 물류센터\n\n원본·OCR 후보와 사용자 입력값은 별도로 보관합니다.')
        for r,doc in enumerate(self.state.aj_documents):
            adjusted=doc['reviewed'] is not None and doc['reviewed']!=doc['ocr']
            for c in range(self.list.columnCount()):
                item=self.list.item(r,c);item.setData(Qt.ItemDataRole.UserRole,'aj-adjusted' if adjusted else None)
                item.setBackground(QColor(244,151,67,102) if adjusted else QColor('#FFFFFF'))
            self.list.item(r,3).setText('미검수' if doc['reviewed'] is None else '수량 수정 '+str(doc['ocr'])+' → '+str(doc['reviewed']) if adjusted else '수량 확인 완료')
        mismatch='\n검수 수량과 실제 이동 수량이 다릅니다. 원문과 기존 값을 덮어쓰지 않습니다.' if a['actual'] is not None and a['actual']!=a['reviewed'] else ''
        self.message.setText('문서 기재 → 사용자 검수 → 실제 이동 확인 → 기존 전표 마감은 별도입니다.\nKPP 잔량·출고 완료·증빙 검수는 자동 변경하지 않습니다.'+mismatch+('\n연결한 출고 증빙의 원본 사본 보관을 확인한 시연 상태입니다.' if a['linked'] else ''))
    def confirm_quantity(self,actual):
        dialog=QDialog(self);dialog.resize(760,450);layout=QVBoxLayout(dialog);layout.setSpacing(16)
        layout.addWidget(label('실제 이동 수량 확인' if actual else '전표 기재 수량 검수','title'))
        layout.addWidget(label('직접 확인한 수량만 입력합니다. 다른 절차는 자동 완료하지 않습니다.','muted'))
        value=line_edit();value.setPlaceholderText('확인한 수량 (판)');day=date_edit(date.fromisoformat(DAY));layout.addWidget(value)
        if actual:layout.addWidget(row(label('실제 확인일'),day))
        notice=label('','muted');layout.addWidget(notice,1)
        def apply():
            try:self.state.confirm_aj(value.text(),actual=actual)
            except ProposalError as exc:notice.setText(str(exc));return
            self.refresh();dialog.accept()
        layout.addWidget(row(button('취소',dialog.reject),button('확인',apply,primary=True,icon_name='check')));dialog_style(dialog);dialog.exec()
    def link_proof(self):
        d=SourcePicker('a',self,proof=True)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        if confirm(self,'원본 사본 보관 확인','선택한 출고 증빙과 같은 원본 bytes를 AJ 소유 자료로 별도 보관하는 설계입니다.\n원래 출고 증빙·원문·완료 상태는 변경하지 않습니다.','연결'):
            self.state.aj['linked']=True;self.refresh()


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.state=PreviewState();self.resize(1920,1080);self.setWindowTitle('업무돌이 · AJ/KPP UI·저장 설계 검토')
        root=QWidget();layout=QVBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(8)
        header=QWidget();h=QVBoxLayout(header);h.setContentsMargins(24,16,24,0);h.addWidget(row(label('업무돌이  |  AJ · KPP','title'),label('합성 메모리 시제품 · 실제 제품/DB 미연결','muted')));layout.addWidget(header)
        self.tabs=QTabWidget();self.aj=AJPage(self.state);self.kpp=KPPPage(self.state);self.tabs.addTab(self.aj,'AJ 전표');self.tabs.addTab(self.kpp,'KPP 관리');layout.addWidget(self.tabs,1)
        foot=label('  확인 전 자동 반영 없음 · 저장/검수/실제 이동/기존 마감 분리 · 프로그램을 닫으면 시연 입력은 사라집니다.','muted');layout.addWidget(foot)
        self.setCentralWidget(root);apply_design(root)


def capture():
    out=ROOT/'output/pallet-step4-v1';out.mkdir(parents=True,exist_ok=True)
    window=PreviewWindow();window.show();window.resize(1920,1080);app=QApplication.instance();app.processEvents()
    def snap(widget,name):app.processEvents();widget.grab().save(str(out/name))
    from pallet_ui.pages import KPPPage as OldKPP
    from memory_demo import MemoryPalletPorts
    old=OldKPP(MemoryPalletPorts());apply_design(old);old.resize(1920,1080);old.show();snap(old,'kpp-before.png');old.hide()
    window.tabs.setCurrentIndex(1);snap(window,'kpp-overview.png')
    window.kpp.tabs.setCurrentIndex(3);snap(window,'kpp-adjustments.png');window.kpp.tabs.setCurrentIndex(0)
    normal=MovementEditor(window.state,window);normal.quantity.setText('5');normal.show();snap(normal,'movement-out.png');normal.hide()
    blocked=MovementEditor(window.state,window,kind='return');blocked.quantity.setText('20');blocked.show();snap(blocked,'movement-blocked.png');blocked.hide()
    retro=MovementEditor(window.state,window,kind='return');retro.day.setDate(date(2026,11,10));retro.quantity.setText('12');retro.show();snap(retro,'movement-retroactive-blocked.png');retro.hide()
    base=MovementEditor(window.state,window,kind='opening',account='c');base.quantity.setText('0');base.show();snap(base,'opening-zero.png');base.hide()
    pick=SourcePicker('a',window);pick.show();pick.list.selectRow(0);snap(pick,'shipment-link.png');pick.hide()
    proof_pick=SourcePicker('a',window,proof=True);proof_pick.show();proof_pick.list.selectRow(0);snap(proof_pick,'proof-link.png');proof_pick.hide()
    window.tabs.setCurrentIndex(0);snap(window,'aj-review.png')
    form=AJForm(window);form.show();snap(form,'aj-form.png');form.hide()
    prompt=Prompt(window,'저장하지 않은 변경','입력한 수량·근거·선택한 연결이 있습니다. 계속 편집하거나 변경을 버릴 수 있습니다.',(('계속 편집','cancel'),('변경 버리기','confirm')));prompt.show();snap(prompt,'unsaved.png');prompt.hide()
    for weight in ('Regular','SemiBold','Bold'):(out/f'Pretendard-{weight}.ttf').write_bytes(read_resource('fonts/Pretendard-'+weight+'.ttf'))
    (out/'capture.json').write_text(json.dumps(dict(synthetic_only=True,database_used=False,qt_scale='1',capture='Qt client renders; not full Windows desktop',screens=[p.name for p in out.glob('*.png')]),ensure_ascii=False,indent=2),encoding='utf-8')
    # No dialog discard callbacks during capture cleanup; no persistent data exists.
    for d in (normal,blocked,retro,base,pick,proof_pick,form,prompt):d.hide();d.deleteLater()
    window.hide();window.deleteLater();old.deleteLater();app.processEvents();print(str(out))


def main():
    sys.addaudithook(guard);app=QApplication([])
    if '--capture' in sys.argv:capture();return 0
    w=PreviewWindow();w.showMaximized();return app.exec()
if __name__=='__main__':raise SystemExit(main())

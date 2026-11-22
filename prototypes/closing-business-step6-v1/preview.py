"""Step 6 proposal: synthetic memory only, shared widgets, no product imports."""
from pathlib import Path
import json
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QApplication,QWidget,QDialog,QVBoxLayout,QHBoxLayout,
    QComboBox,QCheckBox,QTableWidgetItem,QTextBrowser,QHeaderView,QStackedWidget)
from uni_ui.design import apply_design,label,button,module_button,row,panel,table,date_edit,STATUS_ROLE
from model import Spec,fixtures,collect,customer_groups,freight_groups,aj_groups,money,document,TAX


def guard(event,args):
    if event=='sqlite3.connect' or event.startswith(('socket.','winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise PermissionError('UI proposal cannot access DB/network/system settings')


def combo(values):
    w=QComboBox();w.addItems(values);w.setMinimumHeight(48);return w


def fill(w,rows,numeric=(),states=()):
    w.setRowCount(len(rows))
    for r,values in enumerate(rows):
        for c,v in enumerate(values):
            item=QTableWidgetItem(str(v));item.setToolTip(str(v))
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            if states and states[r]:item.setData(STATUS_ROLE,states[r])
            w.setItem(r,c,item)


def polish(w):
    w.setProperty('uniDesignDialogRoot',True);apply_design(w)


class Preview(QDialog):
    def __init__(self,snapshot,sections,parent=None):
        super().__init__(parent);self.snapshot=snapshot;self.sections=tuple(sections)
        self.setWindowTitle('사내 검토용 출력 미리보기');self.resize(1560,900)
        lay=QVBoxLayout(self);lay.setContentsMargins(24,24,24,24);lay.setSpacing(16)
        lay.addWidget(label('출력 미리보기 · 회사 양식 미확정','title'))
        lay.addWidget(label('조회 조건 전체를 고정한 자료입니다. 단순 조회·미리보기로 마감·지급·입금을 완료하지 않습니다.','warning'))
        self.body=QTextBrowser();self.body.setOpenExternalLinks(False);self.body.setOpenLinks(False)
        self.body.setHtml(document(snapshot,self.sections));lay.addWidget(self.body,1)
        self.print=button('실제 인쇄 · 양식 검토 중',enabled=False)
        self.print.setToolTip('회사 양식·출력 항목 승인 뒤 실제 제품에서 별도로 연결합니다.')
        lay.addWidget(row(label('파일 저장·외부 전송도 연결하지 않습니다.','muted'),button('닫기',self.reject),self.print))
        polish(self)


class PrintScope(QDialog):
    def __init__(self,snapshot,kind,parent=None):
        super().__init__(parent);self.snapshot=snapshot;self.preview=None;self.setMinimumWidth(800)
        self.setWindowTitle('출력 대상과 조회 범위 확인')
        lay=QVBoxLayout(self);lay.setContentsMargins(24,24,24,24);lay.setSpacing(16)
        lay.addWidget(label('출력 대상·범위 확인','title'))
        s=snapshot['spec']
        lay.addWidget(label(f'{s.start} ~ {s.end}\n우리 업체: {s.company}\n판매: 판매일 / 운송비: {s.freight_basis} / AJ: {s.aj_basis}'))
        if kind=='sales':lay.addWidget(label('판매 거래처: '+s.customer))
        self.targets={}
        for key,title in ([('sales','판매 확정 내역')] if kind=='sales' else [('freight',f'확정 운임 · {s.carrier}'),('aj','AJ 전표·실제 이동 내역')]):
            cb=QCheckBox(title);cb.setChecked(True);cb.setMinimumHeight(48);self.targets[key]=cb;lay.addWidget(cb)
            cb.toggled.connect(self.update_gate)
        self.count=label('');lay.addWidget(self.count)
        lay.addWidget(label('선택 행·현재 100건 페이지가 아닌 적용된 조회 전체입니다. 확인되지 않은 수량·금액은 추정하지 않습니다.','warning'))
        self.go=button('사내 검토용 미리보기',self.open_preview,primary=True)
        lay.addWidget(row(button('취소',self.reject),self.go));polish(self);self.update_gate()
        self.resize(880,self.sizeHint().height())

    def update_gate(self):
        sections=[k for k,w in self.targets.items() if w.isChecked()]
        self.go.setEnabled(bool(sections))
        self.count.setText(' / '.join(f'{self.targets[k].text()} {len(self.snapshot[k])}건' for k in sections) or '출력 대상을 선택해 주세요.')

    def open_preview(self):
        selected=[k for k,w in self.targets.items() if w.isChecked()]
        if not selected:return
        self.preview=Preview(self.snapshot,selected,self);self.preview.exec()


class Workspace(QWidget):
    def __init__(self,source=None):
        super().__init__();self.source=fixtures() if source is None else source;self.snapshot=None;self.page=0;self.kind='sales';self.dialog=None
        self.setWindowTitle('업무돌이 · 월간 마감 자료 UI·저장 설계 검토');self.resize(1920,1080)
        layout=QVBoxLayout(self);layout.setContentsMargins(32,24,32,24);layout.setSpacing(16)
        layout.addWidget(row(label('월간 마감 자료','title'),label('6단계 UI·저장 설계 / 합성 자료 / 제품 미적용','muted'),stretch=True))
        self.sales_tab=module_button('판매 월간',lambda:self.switch('sales'),checked=True)
        self.operations_tab=module_button('운송비 · AJ 파레트',lambda:self.switch('operations'))
        layout.addWidget(row(self.sales_tab,self.operations_tab,stretch=True))
        self.start=date_edit(QDate(2026,11,1));self.end=date_edit(QDate(2026,11,30))
        self.company=combo(['전체','합성 우리업체 A','합성 우리업체 B'])
        self.query=button('조회',self.reload,primary=True,icon_name='search')
        self.print_scope=button('출력 범위 확인',self.open_scope)
        layout.addWidget(row(label('기간'),self.start,label('~'),self.end,label('우리 업체'),self.company,self.query,self.print_scope,stretch=True))
        self.notice=label('','info');layout.addWidget(self.notice)
        self.body=QStackedWidget();layout.addWidget(self.body,1)
        self.build_sales();self.build_operations()
        self.footer=label('조회·미리보기는 판매 확정·청구·지급·AJ 마감이 아닙니다. DB12 / 일지1 / 달력2 유지 제안 · 저장 구조 변경 없음','muted');layout.addWidget(self.footer)
        for w in (self.start,self.end):w.dateChanged.connect(self.pending)
        self.company.currentTextChanged.connect(self.pending)
        apply_design(self);self.reload()

    def build_sales(self):
        w=QWidget();lay=QVBoxLayout(w);lay.setContentsMargins(0,0,0,0);lay.setSpacing(16)
        lay.addWidget(label('판매일 기준 · 당시 확정값으로 조회','section'))
        self.customer=combo(['전체','합성 한빛유통','합성 새봄상사','합성 바른유통'])
        lay.addWidget(row(label('판매 거래처'),self.customer,label('판매 목록·소계에만 적용','muted'),stretch=True))
        self.customer.currentTextChanged.connect(self.pending)
        lay.addWidget(label('판매 사본·취소는 목록에서 확인하되 합계에서 제외합니다. 세금 미확인은 별도 소계이며 세액을 계산하지 않습니다.','muted'))
        self.sales_table=table(['판매일','거래처 / 우리 업체','품목 · 박스','당시 단가','최종 금액 / 세금','기록 상태'],[])
        lay.addWidget(self.sales_table,1);self.sales_total=label('');lay.addWidget(self.sales_total)
        self.previous=button('이전 100건',lambda:self.turn(-1));self.next=button('다음 100건',lambda:self.turn(1));self.page_caption=label('')
        lay.addWidget(row(self.previous,self.page_caption,self.next,stretch=True))
        self.evidence=label('행을 선택하면 저장 근거를 확인합니다.','muted');lay.addWidget(self.evidence)
        self.sales_table.currentCellChanged.connect(self.sales_selection);self.body.addWidget(w)

    def build_operations(self):
        w=QWidget();lay=QHBoxLayout(w);lay.setContentsMargins(0,0,0,0);lay.setSpacing(24)
        fp,fl=panel('저장된 확정 운임');ap,al=panel('AJ 전표 · 실제 이동')
        self.carrier=combo(['전체','제이엘','고쏙']);self.fb=combo(['배차 확정일','상차 예정일','하차 예정일']);self.ab=combo(['전표 발송일','실제 이동일'])
        fl.addWidget(row(label('운송업체'),self.carrier,label('날짜 기준'),self.fb))
        al.addWidget(row(label('날짜 기준'),self.ab,label('운송업체 선택 영향 없음','muted')))
        fl.addWidget(label('확정 운임 합계 ≠ 실제 청구·지급·정산액','warning'))
        al.addWidget(label('기재 · 검수 · 실제 이동을 구분합니다. OCR 후보는 합산하지 않습니다.','warning'))
        self.freight_table=table(['거래처 / 업체','운송업체 / 결제','확정 운임','확인 상태'],[])
        self.aj_table=table(['전표 / 유형','방향','기재 / 검수','실제 이동','확인 상태'],[])
        fl.addWidget(self.freight_table,1);al.addWidget(self.aj_table,1)
        self.freight_total=label('');self.aj_total=label('');fl.addWidget(self.freight_total);al.addWidget(self.aj_total)
        self.aj_unknown=label('','warning');al.addWidget(self.aj_unknown)
        al.addWidget(button('날짜 미확인 기록 보기',self.show_undated))
        fl.addWidget(button('선택 운임의 저장 근거',lambda:self.show_evidence('freight')))
        al.addWidget(button('선택 전표의 확인 근거',lambda:self.show_evidence('aj')))
        lay.addWidget(fp,1);lay.addWidget(ap,1);self.body.addWidget(w)
        for c in (self.carrier,self.fb,self.ab):c.currentTextChanged.connect(self.pending)

    def spec(self):
        return Spec(self.start.date().toString('yyyy-MM-dd'),self.end.date().toString('yyyy-MM-dd'),self.company.currentText(),self.carrier.currentText(),self.fb.currentText(),self.ab.currentText(),self.customer.currentText())

    def pending(self,*_):
        changed=self.snapshot is None or self.spec()!=self.snapshot['spec']
        self.print_scope.setEnabled(not changed)
        self.notice.setText('조회 조건 변경 · 조회를 눌러야 표시 자료와 출력 범위에 반영됩니다.' if changed else f'적용 기간 {self.snapshot["spec"].start} ~ {self.snapshot["spec"].end} · 선택 행이 아닌 조건 전체 · {self.snapshot["at"]}')
        self.print_scope.setToolTip('변경한 조건을 먼저 조회해 주세요.' if changed else '적용된 조회 전체와 기준 날짜를 확인합니다.')

    def reload(self):
        try:result=collect(self.source,self.spec())
        except ValueError as exc:self.notice.setText(str(exc));self.print_scope.setEnabled(False);return
        self.snapshot=result;self.page=0;self.render();self.pending()

    def switch(self,kind):
        self.kind=kind;self.body.setCurrentIndex(0 if kind=='sales' else 1)
        self.sales_tab.setChecked(kind=='sales');self.operations_tab.setChecked(kind!='sales')

    def render(self):
        values=self.snapshot['sales'][self.page*100:(self.page+1)*100]
        captions={'confirmed':'판매 확정','draft':'검수 사본 · 합계 제외','cancelled':'취소 · 합계 제외'}
        fill(self.sales_table,[(r['day'],r['customer']+'\n'+r['company'],r['item']+f' · {r["boxes"]}박스',money(r['price']),money(r['final'])+' / '+TAX[r['tax']],captions[r['state']]+(' · 원출고 변경' if r['stale'] else '')) for r in values],(3,4),['cancelled' if r['state']=='cancelled' else 'warning' if r['stale'] else '' for r in values])
        groups=customer_groups(self.snapshot)
        self.sales_total.setText('확정 판매 소계 (업체·거래처·세금 구분)\n'+' / '.join(' · '.join((c,customer,TAX[t],money(str(v)))) for (c,customer,t),v in groups.items()) if groups else '조회된 확정 판매가 없습니다.')
        n=len(self.snapshot['sales']);self.page_caption.setText(f'조회 전체 {n}건 · 화면 {len(values)}건 · {self.page+1}페이지')
        self.previous.setEnabled(self.page>0);self.next.setEnabled((self.page+1)*100<n)
        self.evidence.setText('행을 선택하면 당시 값·수기 금액·수정 이력의 출처를 확인합니다.')
        f=self.snapshot['freight'];a=self.snapshot['aj']
        fill(self.freight_table,[(r['customer']+'\n'+r['company'],r['carrier']+' / '+r['payment'],money(r['fare']),r['warning'] or '저장된 확정 운임') for r in f],(2,),['warning' if r['warning'] else '' for r in f])
        fill(self.aj_table,[(r['number']+'\n'+r['kind'],r['direction'],(r['stated'] or '미확인')+' / '+(r['reviewed'] or '미확인'),(r['actual'] or '미확인')+('판' if r['actual'] else ''), '취소 · 소계 제외' if r['state']=='cancelled' else r['warning'] or '실제 이동 확인') for r in a],(2,3),['cancelled' if r['state']=='cancelled' else 'warning' if r['warning'] else '' for r in a])
        self.freight_total.setText(' / '.join(f'{c} · {k}: {money(str(v))}' for (c,k),v in freight_groups(self.snapshot).items()) or '확정 운임 없음')
        self.aj_total.setText('유효한 실제 수량 소계\n'+(' / '.join(f'{c} · {k} · {d}: {v}판' for (c,k,d),v in aj_groups(self.snapshot).items()) or '없음'))
        self.aj_unknown.setText(f'선택 날짜 기준 미확인 {len(self.snapshot["aj_undated"])}건 · 기간 밖으로 단정하지 않음')
        for t in (self.sales_table,self.freight_table,self.aj_table):
            t.clearSelection();t.setCurrentCell(-1,-1)

    def turn(self,delta):
        new=self.page+delta
        if 0<=new<max(1,(len(self.snapshot['sales'])+99)//100):self.page=new;self.render()

    def sales_selection(self,*_):
        index=self.sales_table.currentRow()+self.page*100
        if self.sales_table.currentRow()<0 or not 0<=index<len(self.snapshot['sales']):return
        r=self.snapshot['sales'][index]
        self.evidence.setText(f'{r["customer"]} · 저장 이력 {r["revision"]}회 · '+('수기 최종금액 보존' if r['manual'] else '당시 확정 단가·최종금액')+'\n현재 단가로 다시 계산하지 않음 · 판매 기록 열기/원출고 연결은 제품 적용 단계에서 연결')

    def show_evidence(self,kind):
        t=self.freight_table if kind=='freight' else self.aj_table;i=t.currentRow()
        if i<0:self.notice.setText('근거를 확인할 행을 먼저 선택해 주세요.');return
        r=self.snapshot[kind][i]
        lines=([f'{r["customer"]} / {r["carrier"]} · 이력 {r["revision"]}회',f'확정 운임 {money(r["fare"])} / 참고 운임 {money(r["draft_reference"])} (합산 안 함)',f'상차 예정 {r["loading"]} / 하차 예정 {r["unloading"]}',r['warning'] or '저장된 확정값 · 지급/청구 기록 없음'] if kind=='freight' else [f'{r["number"]} · 이력 {r["revision"]}회',f'기재 {r["stated"] or "미확인"} / 검수 {r["reviewed"] or "미확인"} / 실제 {r["actual"] or "미확인"}',f'OCR 후보 {r["ocr"] or "없음"} · 후보는 합산하지 않음',r['warning'] or '기존 증빙 마감 상태를 변경하지 않습니다.'])
        d=QDialog(self);d.setWindowTitle('저장 근거 · 합성 검토');d.resize(800,460);l=QVBoxLayout(d);l.setContentsMargins(24,24,24,24);l.setSpacing(16)
        l.addWidget(label('선택 기록의 저장 근거','section'));l.addWidget(label('\n\n'.join(lines)),1);l.addWidget(button('닫기',d.reject));polish(d);d.exec()

    def open_scope(self):
        if not self.print_scope.isEnabled():return
        self.dialog=PrintScope(self.snapshot,self.kind,self);self.dialog.exec();self.dialog=None

    def show_undated(self):
        d=QDialog(self);d.setWindowTitle('선택 날짜 기준 미확인');d.resize(880,500)
        l=QVBoxLayout(d);l.setContentsMargins(24,24,24,24);l.setSpacing(16)
        l.addWidget(label('기간 포함 여부를 확인할 기록','section'))
        l.addWidget(label('선택 날짜 기준이 없어 기간 안·밖으로 단정하지 않습니다. 본표·수량 소계에 자동 포함하지 않습니다.','warning'))
        values=self.snapshot['aj_undated']
        l.addWidget(table(['전표','선택 기준','확인 내용'],[(r['number'],self.snapshot['spec'].aj_basis,r['warning'] or '날짜 미확인') for r in values]),1)
        l.addWidget(button('닫기',d.reject));polish(d);d.exec()


def capture():
    app=QApplication.instance();out=ROOT/'output/closing-business-step6-v1';out.mkdir(parents=True,exist_ok=True)
    w=Workspace();w.show();app.processEvents();w.resize(1920,1080)
    def snap(view,name):
        for _ in range(4):app.processEvents()
        assert view.grab().save(str(out/(name+'.png')))
    snap(w,'01-sales-monthly');w.sales_table.selectRow(1);snap(w,'02-manual-amount')
    w.switch('operations');snap(w,'03-freight-aj');w.carrier.setCurrentText('제이엘');snap(w,'04-pending-query');w.reload();snap(w,'05-carrier-applied')
    scope=PrintScope(w.snapshot,'operations',w);scope.show();snap(scope,'06-print-scope');scope.hide()
    pv=Preview(w.snapshot,['freight','aj'],w);pv.show();snap(pv,'07-preview');pv.hide()
    w.ab.setCurrentText('실제 이동일');w.reload();snap(w,'08-actual-date')
    w.switch('sales');w.start.setDate(QDate(2026,12,1));w.end.setDate(QDate(2026,12,31));w.reload();snap(w,'09-empty')
    (out/'capture.json').write_text(json.dumps(dict(synthetic_only=True,storage='memory',database_used=False,reference_size=[1920,1080],capture='Qt client captures, not Windows desktop',qt_scale='1',screens=sorted(p.name for p in out.glob('*.png'))),ensure_ascii=False,indent=2),encoding='utf-8')
    scope.close();w.close();app.processEvents();print(str(out))


def main():
    sys.addaudithook(guard);app=QApplication([])
    if '--capture' in sys.argv:capture();return 0
    w=Workspace();w.showMaximized();return app.exec()


if __name__=='__main__':raise SystemExit(main())

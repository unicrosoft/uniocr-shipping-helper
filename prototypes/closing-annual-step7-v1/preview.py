"""Annual closing UI proposal. Synthetic memory only, no storage/product imports."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QWidget,QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QSpinBox,QTableWidgetItem,QTextBrowser,QHeaderView
from uni_ui.design import apply_design,label,button,module_button,row,table,scroll,STATUS_ROLE
from model import Spec,fixtures,collect,display,document,KINDS,BASES


def guard(event,args):
    if event=='sqlite3.connect' or event.startswith(('socket.','winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise PermissionError('Annual UI proposal blocks DB/network/system writes')


def choice(values):
    w=QComboBox();w.setMinimumHeight(48)
    for key,title in values.items():w.addItem(title,key)
    return w


def fill(w,values,numeric=(),warnings=()):
    w.blockSignals(True);w.setRowCount(len(values))
    for i,values_ in enumerate(values):
        for j,value in enumerate(values_):
            item=QTableWidgetItem(str(value));item.setToolTip(str(value));item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if j in numeric else Qt.AlignmentFlag.AlignLeft))
            if warnings and warnings[i]:item.setData(STATUS_ROLE,warnings[i])
            w.setItem(i,j,item)
    w.clearSelection();w.setCurrentCell(-1,-1);w.blockSignals(False)


class TextDialog(QDialog):
    def __init__(self,title,parent=None):
        super().__init__(parent);self.setWindowTitle(title);self.resize(1500,900)
        self.lay=QVBoxLayout(self);self.lay.setContentsMargins(24,24,24,24);self.lay.setSpacing(16)
        self.lay.addWidget(label(title,'title'));self.setProperty('uniDesignDialogRoot',True)


class Preview(TextDialog):
    def __init__(self,snapshot,parent=None):
        super().__init__('연간 검토 자료 · 회사 양식 미확정',parent)
        self.body=QTextBrowser();self.body.setOpenLinks(False);self.body.setOpenExternalLinks(False);self.body.setHtml(document(snapshot));self.lay.addWidget(self.body,1)
        self.print=button('실제 인쇄 · 양식 검토 중',enabled=False)
        self.lay.addWidget(row(button('닫기',self.reject),self.print,label('연간 조회 전체 · 합성 시안 · 저장/정산 완료 아님','muted')));apply_design(self)


class Details(TextDialog):
    def __init__(self,rows,spec,title,parent=None):
        super().__init__(title,parent)
        self.lay.addWidget(label('원기록의 당시 값·상태를 보여주는 제안입니다. 취소·후보·미확인 사유를 숨기거나 자동 승인하지 않습니다.','warning'))
        headers=['기준 날짜','우리 업체 / 분류','보관 값','기록 상태 / 확인 사유']
        values=[]
        for r in rows:
            if spec.kind=='sales':stored=f'{r["name"]} / {r["quantity"]}박스\n당시 단가 {r["price"]}원 / 최종 {display(r["value"],spec.kind)}'
            elif spec.kind=='aj':stored=f'기재 {r["stated"]} / 검수 {r["reviewed"] or "미확인"}\n실제 {display(r["value"],spec.kind) if r["value"] is not None else "미확인"}'
            else:stored=display(r['value'],spec.kind) if r['value'] is not None else '확정 운임 미확인'
            values.append((r.get(spec.basis) or '미확인',r['company_name']+'\n'+r.get('customer_name',r.get('carrier',r.get('pallet',''))),stored,r['state']+'\n'+r.get('warning','')))
        self.grid=table(headers,values,numeric_columns=(2,));self.lay.addWidget(self.grid,1)
        self.lay.addWidget(label(f'전체 {len(rows)}행 · 출처 {len({r["id"] for r in rows})}건 · 합성 UI에서만 확인','muted'))
        self.lay.addWidget(button('닫기',self.reject));apply_design(self)


class Workspace(QWidget):
    def __init__(self,source=None):
        super().__init__();self.source=fixtures() if source is None else source;self.snapshot=None;self.child=None;self.kind='sales';self.failed=False
        self.setWindowTitle('업무돌이 · 7단계 연간 마감 UI·저장 설계');self.resize(1920,1080)
        outer=QVBoxLayout(self);outer.setContentsMargins(32,24,32,24);outer.setSpacing(16)
        badge=label('0.2.43 기준 · 합성 시안 · 제품 미적용','muted');badge.setMinimumWidth(480)
        outer.addWidget(row(label('연간 마감','title'),badge,stretch=True))
        outer.addWidget(label('선택 연도 1~12월 · 판매 / 확정 운임 / AJ 각각 집계 · 회사 양식 미확정','muted'))
        self.tabs={k:module_button(v,lambda checked=False,key=k:self.switch(key),checked=k==self.kind) for k,v in KINDS.items()}
        deferred=label('파지 마감은 이번 단계에서 제외','muted');deferred.setMinimumWidth(320)
        outer.addWidget(row(*self.tabs.values(),deferred,stretch=True))
        self.year=QSpinBox();self.year.setRange(1,9999);self.year.setValue(2026);self.year.setMinimumHeight(48);self.year.setMinimumWidth(140)
        self.company=choice({'all':'전체 회사','A':'합성 우리 업체 A','B':'합성 우리 업체 B'});self.company.setMinimumWidth(240)
        self.basis=choice(BASES['sales']);self.basis.setMinimumWidth(224)
        self.query=button('샘플 조회',self.reload,primary=True,icon_name='search')
        outer.addWidget(row(label('조회 연도'),self.year,label('우리 업체'),self.company,label('날짜 기준'),self.basis,self.query,stretch=True))
        self.notice=label('','info');outer.addWidget(self.notice)
        self.content=QWidget();body=QHBoxLayout(self.content);body.setContentsMargins(0,0,0,0);body.setSpacing(24)
        left=QWidget();ll=QVBoxLayout(left);ll.setContentsMargins(0,0,0,0);ll.setSpacing(16)
        ll.addWidget(label('집계 그룹 · 서로 합치지 않습니다','section'))
        self.groups=table(['우리 업체','거래처·세금 / 운송업체 / 유형·방향','연간 소계'],[],numeric_columns=(2,))
        self.groups.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Fixed);self.groups.setColumnWidth(0,144)
        self.groups.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Fixed);self.groups.setColumnWidth(2,176)
        ll.addWidget(self.groups,1);self.rule=label('','warning');ll.addWidget(self.rule)
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(0,0,0,0);rl.setSpacing(16)
        self.group_caption=label('집계 그룹을 선택해 주세요.','section');rl.addWidget(self.group_caption)
        self.months=table(['월','출처 건수','품목·자료 행','집계값','합계 제외 행'],[],numeric_columns=(1,2,3,4));self.months.verticalHeader().setDefaultSectionSize(44);rl.addWidget(self.months,1)
        self.total=label('','section');rl.addWidget(self.total)
        body.addWidget(left,1);body.addWidget(right,2);outer.addWidget(scroll(self.content),1)
        self.footnote=label('','muted');outer.addWidget(self.footnote)
        self.detail=button('선택 월의 원기록 보기',self.open_detail,icon_name='search');self.unknown=button('날짜 미확인 기록 보기',self.open_unknown)
        self.preview=button('조회 전체 미리보기',self.open_preview)
        storage=label('읽기 전용 설계 · DB12 / 일지1 / 달력2 유지','muted');storage.setMinimumWidth(440)
        outer.addWidget(row(self.detail,self.unknown,self.preview,storage,stretch=True))
        self.year.valueChanged.connect(self.pending);self.company.currentIndexChanged.connect(self.pending);self.basis.currentIndexChanged.connect(self.pending)
        self.groups.currentCellChanged.connect(self.select_group);self.months.currentCellChanged.connect(self.gate)
        apply_design(self);self.reload()

    def spec(self):return Spec(self.year.value(),self.company.currentData(),self.kind,self.basis.currentData())

    def pending(self,*_):
        if self.snapshot and self.spec()!=self.snapshot['spec']:self.notice.setText('조회 조건 변경 · 샘플 조회 후 월별 집계·원기록·미리보기에 반영됩니다. 기존 표시는 유지합니다.')
        self.gate()

    def gate(self,*_):
        valid=bool(self.snapshot and not self.failed and self.snapshot['spec']==self.spec())
        self.detail.setEnabled(valid and self.groups.currentRow()>=0 and self.months.currentRow()>=0)
        self.unknown.setEnabled(valid and bool(self.snapshot['unknown']));self.preview.setEnabled(valid)

    def switch(self,kind):
        self.kind=kind
        for k,w in self.tabs.items():w.setChecked(k==kind)
        self.basis.blockSignals(True);self.basis.clear()
        for k,v in BASES[kind].items():self.basis.addItem(v,k)
        self.basis.blockSignals(False);self.pending()

    def reload(self):
        try:snapshot=collect(self.source,self.spec())
        except ValueError as exc:self.failed=True;self.notice.setText(str(exc));self.gate();return
        self.snapshot=snapshot;self.failed=False;s=self.snapshot['spec']
        fill(self.groups,[(g['company'],g['label']+('\n'+g['customer_number'] if g['customer_number'] else ''),display(g['amount'],s.kind)) for g in snapshot['groups']],(2,))
        self.groups.resizeRowsToContents()
        fill(self.months,[]);self.group_caption.setText('좌측 집계 그룹 선택');self.total.setText('그룹별 연간 소계를 확인합니다.')
        self.notice.setText(f'적용 {s.start} ~ {s.end} / {KINDS[s.kind]} / {BASES[s.kind][s.basis]} · 합성 자료')
        self.rule.setText({'sales':'확정 판매의 당시 최종금액 · 업체/거래처/세금별 소계. 사본·취소 제외, 현재 단가 재계산 안 함.','freight':'저장된 확정 운임만 집계. 명시적 0원 보존. 청구·지급·정산액이 아니며 원출고 취소와 운임 취소는 구분.','aj':'유효한 실제 확인 수량만 유형·방향별 집계. 기재/검수/OCR 후보는 실제량으로 대체하지 않음. 잔량 계산 아님.'}[s.kind])
        self.footnote.setText(f'날짜 미확인 별도 {len(snapshot["unknown"])}행 · 연도 포함 여부 미확정 / 자료 없음과 명시적 0원은 구분 / 표시는 정산 확정이 아닙니다.')
        self.gate()
        if snapshot['groups']:self.groups.selectRow(0)

    def select_group(self,*_):
        i=self.groups.currentRow()
        if not self.snapshot or i<0:return
        g=self.snapshot['groups'][i];s=self.snapshot['spec'];self.group_caption.setText(g['company']+' / '+g['label'])
        fill(self.months,[(str(m['month'])+'월',m['sources'],m['lines'],display(m['amount'],s.kind),m['excluded']) for m in g['months']],(1,2,3,4),['warning' if m['excluded'] else '' for m in g['months']])
        self.total.setText('이 그룹의 연간 소계  '+display(g['amount'],s.kind));self.gate()

    def show_child(self,dialog):
        self.child=dialog;dialog.exec();dialog.deleteLater();self.child=None

    def open_detail(self):
        if not self.detail.isEnabled():return
        g=self.snapshot['groups'][self.groups.currentRow()];m=g['months'][self.months.currentRow()]
        self.show_child(Details(m['rows'],self.snapshot['spec'],f'{m["month"]}월 · 원기록 확인',self))

    def open_unknown(self):
        if self.unknown.isEnabled():self.show_child(Details(self.snapshot['unknown'],self.snapshot['spec'],'날짜 미확인 · 연도 포함 여부 확인 필요',self))

    def open_preview(self):
        if self.preview.isEnabled():self.show_child(Preview(self.snapshot,self))


def capture():
    app=QApplication.instance();out=ROOT/'output/closing-annual-step7-v1';out.mkdir(parents=True,exist_ok=True)
    w=Workspace();w.show();app.processEvents();w.resize(1920,1080)
    def snap(view,name):
        for _ in range(4):app.processEvents()
        assert view.grab().save(str(out/(name+'.png')))
    snap(w,'01-sales');w.months.selectRow(0);d=Details(w.snapshot['groups'][0]['months'][0]['rows'],w.snapshot['spec'],'1월 · 당시 값·수기 금액·취소 기록',w);d.show();snap(d,'02-source');d.close()
    w.year.setValue(2025);snap(w,'03-pending');w.year.setValue(2026);w.reload()
    for kind,name in [('freight','04-freight'),('aj','05-aj')]:w.switch(kind);w.reload();snap(w,name)
    w.basis.setCurrentIndex(1);w.reload();snap(w,'06-aj-actual')
    d=Details(w.snapshot['unknown'],w.snapshot['spec'],'날짜 미확인 · 연도 포함 여부 확인 필요',w);d.show();snap(d,'07-unknown');d.close()
    p=Preview(w.snapshot,w);p.show();snap(p,'08-preview');p.close()
    w.year.setValue(2024);w.reload();snap(w,'09-empty');w.close()
    (out/'capture.json').write_text(json.dumps(dict(synthetic_only=True,database_used=False,storage='memory',qt_scale='1',reference_client_size=[1920,1080],capture='Qt client; not full Windows desktop',screens=sorted(p.name for p in out.glob('*.png'))),ensure_ascii=False,indent=2),encoding='utf-8')
    print(str(out))


def main():
    sys.addaudithook(guard);app=QApplication([])
    if '--capture' in sys.argv:capture();return 0
    w=Workspace();w.showMaximized();return app.exec()


if __name__=='__main__':raise SystemExit(main())

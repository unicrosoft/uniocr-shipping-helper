"""Customer ledger review only. No product DB, printing or fax engine."""
from pathlib import Path
import json,sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
from PySide6.QtCore import Qt,QDate
from PySide6.QtWidgets import QApplication,QWidget,QDialog,QVBoxLayout,QHBoxLayout,QComboBox,QTableWidgetItem,QTextBrowser,QHeaderView
from uni_ui.design import apply_design,label,button,row,table,date_edit,line_edit,STATUS_ROLE
from model import Spec,fixtures,collect,totals,cells,document,TAX


def guard(event,args):
    if event=='sqlite3.connect' or event.startswith(('socket.','winreg.CreateKey','winreg.SetValue','winreg.Delete')):raise PermissionError('Ledger design cannot use DB/network/system writes')


def fill(view,rows,*,numeric=(),states=()):
    view.blockSignals(True);view.setRowCount(len(rows))
    for i,values in enumerate(rows):
        for c,value in enumerate(values):
            item=QTableWidgetItem(str(value));item.setToolTip(str(value));item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter|(Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            if states and states[i]:item.setData(STATUS_ROLE,states[i])
            view.setItem(i,c,item)
    view.resizeRowsToContents()
    for i in range(view.rowCount()):
        lines=max(view.item(i,c).text().count('\n')+1 for c in range(view.columnCount()))
        view.setRowHeight(i,max(view.rowHeight(i)+16,view.fontMetrics().height()*lines+16))
    view.clearSelection();view.setCurrentCell(-1,-1);view.blockSignals(False)


def polish(d):d.setProperty('uniDesignDialogRoot',True);apply_design(d)


class Preview(QDialog):
    def __init__(self,snapshot,group,parent=None):
        super().__init__(parent);self.setWindowTitle('선택 거래처의 판매 마감원장 미리보기');self.resize(1560,900)
        l=QVBoxLayout(self);l.setContentsMargins(24,24,24,24);l.setSpacing(16)
        l.addWidget(label('선택 거래처 1곳 · 미리보기','title'))
        self.body=QTextBrowser();self.body.setOpenLinks(False);self.body.setOpenExternalLinks(False);l.addWidget(self.body,1)
        self.print=button('인쇄·파일 저장 · 양식 검토 중',enabled=False)
        l.addWidget(row(button('닫기',self.reject),self.print,label('팩스 연동은 이번 단계에서 보류','muted'),stretch=True));polish(self)
        self.body.setHtml(document(snapshot,group))


class Exclusions(QDialog):
    def __init__(self,group,parent=None):
        super().__init__(parent);self.setWindowTitle('제외·날짜 미확인 기록');self.resize(1480,840)
        l=QVBoxLayout(self);l.setContentsMargins(24,24,24,24);l.setSpacing(16)
        l.addWidget(label('제외·날짜 미확인 기록','title'))
        l.addWidget(label('이 거래처의 날짜 미확인 건은 선택 기간에 속하는지 추정하지 않습니다. 검수 사본·취소는 확정 판매 소계에서 제외합니다.','warning'))
        self.grid=table(['판매일','품목·규격','수량','당시 단가','최종 금액·세금','확인 사유'],[],numeric_columns=(2,3,4));l.addWidget(self.grid,1)
        l.addWidget(button('닫기',self.reject));polish(self)
        rows=group['excluded']+group['unknown'];values=[]
        for r in rows:
            v=cells(r);v[-1]=r['warning'] or '합계 제외';values.append(v)
        fill(self.grid,values,numeric=(2,3,4),states=['cancelled' if r['state']=='cancelled' else 'warning' for r in rows])


class Workspace(QWidget):
    def __init__(self,source=None):
        super().__init__();self.source=fixtures() if source is None else source;self.snapshot=None;self.child=None;self.failed=False
        self.setWindowTitle('업무돌이 · 거래처별 판매 마감원장 검토 시안');self.resize(1920,1080)
        outer=QVBoxLayout(self);outer.setContentsMargins(32,24,32,24);outer.setSpacing(16)
        subtitle=label('0.2.44 기준 · 합성 UI 시안 · 제품 미적용','muted');subtitle.setMinimumWidth(480)
        outer.addWidget(row(label('거래처별 판매 마감원장','title'),subtitle,stretch=True))
        outer.addWidget(label('선택 거래처의 확정 판매를 검토합니다. 입금·이월·미수·잔액은 계산하지 않습니다. 팩스 연동은 보류입니다.','info'))
        self.start=date_edit(QDate(2026,11,1));self.end=date_edit(QDate(2026,11,30))
        self.company=QComboBox();self.company.setMinimumHeight(48);self.company.setMinimumWidth(224)
        for k,v in {'all':'전체 회사','A':'합성 우리 업체 A','B':'합성 우리 업체 B'}.items():self.company.addItem(v,k)
        self.search=line_edit(placeholder='거래처명·사업자번호');self.search.setMinimumWidth(240)
        self.query=button('샘플 조회',self.reload,primary=True,icon_name='search')
        outer.addWidget(row(label('판매일'),self.start,label('~'),self.end,label('우리 업체'),self.company,self.search,self.query,stretch=True))
        self.applied=label('','muted');outer.addWidget(self.applied)
        split=QWidget();columns=QHBoxLayout(split);columns.setContentsMargins(0,0,0,0);columns.setSpacing(24)
        left=QWidget();ll=QVBoxLayout(left);ll.setContentsMargins(0,0,0,0);ll.setSpacing(16)
        ll.addWidget(label('거래처 목록 · 업체별로 분리','section'))
        self.groups=table(['거래처 / 우리 업체','확정 판매','확정 금액 · 세금별'],[],numeric_columns=(1,2));ll.addWidget(self.groups,1)
        self.groups.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);self.groups.setColumnWidth(0,248);self.groups.setColumnWidth(1,112);self.groups.setColumnWidth(2,240)
        ll.addWidget(label('동명 거래처도 기존 연결이 다르면 합치지 않습니다. 전화번호를 팩스번호로 사용하지 않습니다.','warning'))
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(0,0,0,0);rl.setSpacing(16)
        self.heading=label('선택 거래처','section');rl.addWidget(self.heading)
        self.scope=label('','muted');rl.addWidget(self.scope)
        self.records=table(['판매일','품목 · 규격','수량','당시 단가','최종 금액 · 세금','비고 · 확인 사유'],[],numeric_columns=(2,3,4));rl.addWidget(self.records,1)
        self.records.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);self.records.horizontalHeader().setStretchLastSection(True)
        for i,w in enumerate((140,224,120,144,200,280)):self.records.setColumnWidth(i,w)
        self.total=label('','section');rl.addWidget(self.total)
        self.excluded_notice=label('','warning');rl.addWidget(self.excluded_notice)
        columns.addWidget(left,1);columns.addWidget(right,2);outer.addWidget(split,1)
        self.notice=label('','info');outer.addWidget(self.notice)
        self.exclusions=button('제외·날짜 미확인 기록 보기',self.open_exclusions)
        self.preview=button('선택 거래처 미리보기',self.open_preview)
        note=label('사내 검토용 · 회사 양식 미확정 · 저장/인쇄/전송 미연결','muted');note.setMinimumWidth(600)
        outer.addWidget(row(self.exclusions,self.preview,note,stretch=True))
        self.groups.currentCellChanged.connect(self.selected)
        for w in (self.start,self.end):w.dateChanged.connect(self.pending)
        self.company.currentIndexChanged.connect(self.pending);self.search.textChanged.connect(self.pending);self.search.returnPressed.connect(self.reload)
        apply_design(self)
        self.records.setColumnWidth(0,max(140,self.records.fontMetrics().horizontalAdvance('2026-11-30')+40))
        self.reload()

    def spec(self):return Spec(self.start.date().toString('yyyy-MM-dd'),self.end.date().toString('yyyy-MM-dd'),self.company.currentData(),self.search.text())

    def group(self):
        i=self.groups.currentRow()
        return self.snapshot['groups'][i] if self.snapshot and 0<=i<len(self.snapshot['groups']) else None

    def gate(self):
        valid=bool(self.snapshot and not self.failed and self.spec()==self.snapshot['spec'] and self.group())
        self.preview.setEnabled(valid)
        self.exclusions.setEnabled(valid and bool(self.group()['excluded'] or self.group()['unknown']))

    def pending(self,*_):
        if self.snapshot and self.spec()!=self.snapshot['spec']:self.notice.setText('조회 조건 변경 · 샘플 조회를 눌러 표시 자료와 미리보기 범위에 반영해 주세요. 이전 표시는 유지합니다.')
        self.gate()

    def reload(self):
        try:value=collect(self.source,self.spec())
        except ValueError as exc:self.failed=True;self.notice.setText(str(exc));self.gate();return
        old=self.group();key=old['key'] if old and self.snapshot['spec']==value['spec'] else None
        self.snapshot=value;self.failed=False
        fill(self.groups,[(g['customer']+'\n'+g['company']+'\n'+(g['business'] or '사업자번호 미확인'),f'{g["count"]}건\n{g["lines"]}품목행',totals(g)) for g in value['groups']],numeric=(1,2))
        s=value['spec'];self.applied.setText('적용 판매일 '+s.start+' ~ '+s.end+' / '+self.company.currentText()+' / 거래처 검색 '+(s.query or '전체'))
        fill(self.records,[]);self.heading.setText('조회된 내용이 없습니다.' if not value['groups'] else '거래처를 선택해 주세요.')
        self.scope.setText('');self.total.setText('');self.excluded_notice.setText('')
        self.notice.setText('합성 시안 조회 완료 · 실제 DB·저장·팩스 연결 없음')
        if value['groups']:self.groups.selectRow(next((i for i,g in enumerate(value['groups']) if g['key']==key),0))
        self.gate()

    def selected(self,*_):
        g=self.group()
        if not g:self.gate();return
        self.heading.setText(g['company']+' → '+g['customer'])
        self.scope.setText('사업자번호 '+(g['business'] or '미확인')+f' / 확정 판매 {g["count"]}건 · 품목 {g["lines"]}행 / 선택한 업체·거래처만 표시')
        fill(self.records,[cells(r) for r in g['rows']],numeric=(2,3,4),states=['warning' if r['warning'] else '' for r in g['rows']])
        self.total.setText(totals(g));self.excluded_notice.setText(f'검수 사본·취소 제외 {len(g["excluded"])}행 / 날짜 미확인 별도 {len(g["unknown"])}행 · 선택 기간 포함 여부 미확정')
        self.gate()

    def show_child(self,d):self.child=d;d.exec();d.deleteLater();self.child=None

    def open_exclusions(self):
        if self.exclusions.isEnabled():self.show_child(Exclusions(self.group(),self))

    def open_preview(self):
        if self.preview.isEnabled():self.show_child(Preview(self.snapshot,self.group(),self))


def capture():
    app=QApplication.instance();out=ROOT/'output/customer-ledger-step8-v1';out.mkdir(parents=True,exist_ok=True)
    w=Workspace();w.show();app.processEvents();w.resize(1920,1080)
    def snap(widget,name):
        for _ in range(4):app.processEvents()
        assert widget.grab().save(str(out/(name+'.png')))
    snap(w,'01-customer-ledger')
    d=Preview(w.snapshot,w.group(),w);d.show();snap(d,'02-selected-preview');d.close()
    d=Exclusions(w.group(),w);d.show();snap(d,'03-exclusions');d.close()
    w.groups.selectRow(1);snap(w,'04-other-company');w.groups.selectRow(3);snap(w,'05-zero-unknown-tax')
    w.search.setText('합성 한빛');snap(w,'06-pending');w.search.setText('해당없음');w.reload();snap(w,'07-empty')
    (out/'capture.json').write_text(json.dumps(dict(synthetic_only=True,database_used=False,storage='memory',qt_scale='1',reference_client_size=[1920,1080],screens=sorted(p.name for p in out.glob('*.png')),capture='Qt client; not full Windows desktop'),ensure_ascii=False,indent=2),encoding='utf-8')
    w.close();app.processEvents();print(str(out))


def main():
    sys.addaudithook(guard);app=QApplication([])
    if '--capture' in sys.argv:capture();return 0
    w=Workspace();w.showMaximized();return app.exec()


if __name__=='__main__':raise SystemExit(main())

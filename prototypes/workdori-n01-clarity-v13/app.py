"""N01 only: evidence-aware display; no product/DB/settings/EXE changes."""
from pathlib import Path
from datetime import date
import importlib.util,sys
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'workdori-readable-light-v13-all'
sys.path.insert(0,str(OLD))
spec=importlib.util.spec_from_file_location('full_v13',OLD/'app.py')
base=importlib.util.module_from_spec(spec);sys.modules[spec.name]=base;spec.loader.exec_module(base)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication,QTableWidget,QTableWidgetItem,QHeaderView,QWidget,QVBoxLayout,QScrollArea,QMainWindow
load_fonts=base.load_fonts;tabular=base.tabular
RAW_TIME_ROLE=Qt.ItemDataRole.UserRole+20

def time_caption(raw,kind):
    value=raw.strip() if isinstance(raw,str) else ''
    if value in ('','시간 미정','시간미정','미정'):return '미정'
    return value+'\n'+{'loading':'상차 예정','visit':'방문 예정'}.get(kind,'구분 미확인')

def fixture_time_kind(record):
    """Readonly evidence match within the existing fixed synthetic request set."""
    if record['state']=='방문출고':return 'visit','기존 출고 유형: 방문출고'
    stamp=record['day'].strftime('%m.%d')+' '+record['time']
    matches=[r for r in base.h.DISPATCH if r[0]==record['customer'] and r[1]==stamp]
    if len(matches)==1:return 'loading','기존 배차 시안의 명시적 상차일시: '+matches[0][1]
    return 'unknown','현재 합성 자료에서 상차·하차 시각의 구분 근거를 확인하지 못했습니다.'

def actual_day_caption(confirmed_day):
    """Accept only an explicit calendar date. No planned/completion-date fallback."""
    if not isinstance(confirmed_day,str):return '미확인'
    try:
        value=date.fromisoformat(confirmed_day)
        if value.isoformat()!=confirmed_day:return '미확인'
    except ValueError:return '미확인'
    return value.strftime('%Y.%m.%d')

class Surface(base.Surface):
    def apply_skin(self,root):
        super().apply_skin(root)
        # The shared table styler refreshes generic tooltips. Restore N01's
        # more specific source/date explanations after that existing pass.
        if hasattr(self,'time_evidence'):
            for r,evidence in enumerate(self.time_evidence):
                self.home_shipments.item(r,0).setToolTip('기존 시각: '+evidence['raw']+'\n'+evidence['reason'])
        if hasattr(self,'home_proofs'):
            self.home_proofs.horizontalHeaderItem(1).setToolTip('실제 출고일입니다. 출고 예정일이나 배송 완료 확인일로 대신하지 않습니다.')
            for r in range(self.home_proofs.rowCount()):
                self.home_proofs.item(r,1).setToolTip('실제 출고일을 확인할 근거가 연결되지 않았습니다. 예정일·배송 완료 확인 시각으로 대신하지 않습니다.')
    def home(self):
        page=super().home()
        self.home_shipments.horizontalHeaderItem(0).setText('예정 시각')
        self.home_shipments.horizontalHeaderItem(0).setToolTip('기존 시각 값을 유지하며 명시된 근거가 있는 행에만 상차·방문 구분을 표시합니다. 미분류는 하차 예정으로 추측하지 않습니다.')
        records=[r for r in base.h.SHIPMENTS if r['day']==base.h.TODAY]
        self.time_evidence=[]
        for r in range(self.home_shipments.rowCount()):
            item=self.home_shipments.item(r,0);raw=item.text()
            kind,reason=fixture_time_kind(records[r]) if r<len(records) else ('unknown','합성 완료·취소 표시 행에는 시각의 의미를 확인할 근거가 없습니다.')
            item.setData(RAW_TIME_ROLE,raw);item.setText(time_caption(raw,kind));item.setToolTip('기존 시각: '+raw+'\n'+reason)
            self.time_evidence.append(dict(raw=raw,kind=kind,reason=reason))
        proof=next(t for t in page.findChildren(QTableWidget)
            if t.columnCount()==2 and t.horizontalHeaderItem(1).text()=='확인할 내용')
        self.home_proofs=proof
        proof.insertColumn(1);proof.setHorizontalHeaderLabels(('거래처명','출고일','확인 내용'))
        # The existing two proof rows have no actual-shipping-day evidence.
        # Never join by customer name: the same customer has multiple shipments.
        for r in range(proof.rowCount()):
            item=QTableWidgetItem(actual_day_caption(None))
            item.setToolTip('실제 출고일을 확인할 근거가 연결되지 않았습니다. 예정일·배송 완료 확인 시각으로 대신하지 않습니다.')
            proof.setItem(r,1,item)
        proof.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        proof.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Fixed);proof.setColumnWidth(1,144)
        proof.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        return page

class Window(base.Window):
    def __init__(self):
        QMainWindow.__init__(self);self.setWindowTitle('업무돌이 · N01 정보 명확화 시제품')
        self.surface=Surface();area=QScrollArea();area.setWidget(self.surface);self.setCentralWidget(area);self.resize(1600,1000)

def main():
    app=QApplication.instance() or QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f))
    w=Window();w.show();return app.exec()
if __name__=='__main__':raise SystemExit(main())

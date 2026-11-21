"""Single-module UI preview, with a caller-owned detail/return placeholder."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))

def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise PermissionError('UI-only preview: no database or network')
sys.addaudithook(audit)

from PySide6.QtWidgets import QApplication,QMainWindow,QStackedWidget,QWidget,QVBoxLayout
from uni_ui.design import apply_design,label,button,multiline_edit
from closing_ui import ClosingWorkspace
from closing_ui.panels import FREIGHT_HEADERS,AJ_HEADERS
from fixtures import MemoryClosingPorts


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 6번 마감·정산 UI 단독 검토');self.resize(1920,1009)
        self.ports=MemoryClosingPorts();self.page=ClosingWorkspace(self.ports)
        self.pages=QStackedWidget();self.pages.addWidget(self.page);self.setCentralWidget(self.pages)
        self.detail=QWidget();body=QVBoxLayout(self.detail);body.setContentsMargins(32,32,32,24);body.setSpacing(24)
        body.addWidget(label('관련 출고 상세 · 연결 검토','title'))
        body.addWidget(label('선택한 합성 내역만 확인하는 UI입니다. 실제 출고 상세·업무 처리 기능은 연결하지 않았습니다.','muted'))
        self.detail_text=multiline_edit(read_only=True);body.addWidget(self.detail_text,1)
        self.back=button('‹ 마감 조회로 복귀',lambda:self.pages.setCurrentWidget(self.page))
        body.addWidget(self.back);apply_design(self.detail);self.pages.addWidget(self.detail)
        self.page.record_requested.connect(self.show_record)

    def show_record(self,record):
        headers=FREIGHT_HEADERS if record.section=='freight' else AJ_HEADERS
        lines=['운송비 마감' if record.section=='freight' else 'AJ 파레트 마감','']
        lines.extend(caption+'  '+value for caption,value in zip(headers,record.values))
        lines.extend(['','확정 운임과 실제 지급·정산 완료는 별도입니다.' if record.section=='freight' else '문서 기재 수량과 실제 이동·전표 마감 완료는 별도입니다.',
            '원래 출고로 연결하는 규칙은 이번 UI에서 새로 정하지 않습니다.'])
        self.detail_text.setPlainText('\n'.join(lines));self.pages.setCurrentWidget(self.detail)

    def closeEvent(self,event):
        if self.page.dialog is not None:event.ignore()
        else:event.accept()


def main():
    app=QApplication([]);window=PreviewWindow();window.showMaximized();return app.exec()
if __name__=='__main__':raise SystemExit(main())

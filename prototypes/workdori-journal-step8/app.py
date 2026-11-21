"""Standalone review harness. No production feature or persistence imports."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'libraries/uni-ui/src'))
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise PermissionError('Journal UI preview does not open databases or networks')
sys.addaudithook(audit)
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QStackedWidget
from uni_ui.design import apply_design,button,row,label
from journal_ui import JournalWorkspace
from memory_demo import MemoryJournalPorts


class PreviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 8번 업무일지 UI 단독 검토');self.resize(1920,1009)
        self.ports=MemoryJournalPorts();self.page=JournalWorkspace(self.ports)
        root=QWidget();layout=QVBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        tools=QWidget();v=QVBoxLayout(tools);v.setContentsMargins(32,16,32,0)
        self.leave=button('다른 화면 이동 시연',self.leave_page)
        heading=label('N15 · 업무일지 단독 검토','muted');heading.setWordWrap(False)
        v.addWidget(row(heading,self.leave,stretch=True));apply_design(tools);layout.addWidget(tools)
        self.pages=QStackedWidget();self.pages.addWidget(self.page)
        empty=QWidget();ev=QVBoxLayout(empty);ev.setContentsMargins(32,32,32,32)
        ev.addWidget(label('이동·복귀 확인용 빈 화면','section'));self.back=button('업무일지로 복귀',self.return_page);ev.addWidget(self.back);ev.addStretch();apply_design(empty)
        self.pages.addWidget(empty);layout.addWidget(self.pages,1);self.setCentralWidget(root)

    def leave_page(self):self.page.request_leave(lambda:(self.pages.setCurrentIndex(1),self.leave.setEnabled(False)))
    def return_page(self):self.pages.setCurrentIndex(0);self.leave.setEnabled(True)
    def closeEvent(self,event):
        if self.page.comment_dirty or self.page.dialog is not None:event.ignore();self.page.request_close(self.close)
        else:event.accept()


def main():
    app=QApplication([]);window=PreviewWindow();window.showMaximized();return app.exec()
if __name__=='__main__':raise SystemExit(main())

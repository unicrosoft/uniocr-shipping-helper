"""Review EXE only. Never imports production business modules or stored data."""
import sys
from pathlib import Path
from loader import prepare,adapter,load
prepare()

def audit(event,args):
    if event in ('sqlite3.connect','socket.connect') or event.startswith(('winreg.CreateKey','winreg.SetValue','winreg.Delete')):
        raise PermissionError('UI review does not use databases, network or Windows registration')
sys.addaudithook(audit)

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QMainWindow,QWidget,QVBoxLayout,QStackedWidget
from uni_ui.pages import PageMenu,Page,PageSpec
from uni_ui.design import label,button,apply_design,multiline_edit
from uni_ui.design.workspace import DesignHome

class ReviewMenu(PageMenu):
    route=None
    def select(self,key):
        if self.route is None:return super().select(key)
        return self.route(key,lambda:super(ReviewMenu,self).select(key))

class ClosingReview(QWidget):
    def __init__(self):
        super().__init__()
        from closing_ui import ClosingWorkspace
        self.page=ClosingWorkspace(load(6,'fixtures').MemoryClosingPorts())
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.stack=QStackedWidget();self.stack.addWidget(self.page);layout.addWidget(self.stack)
        detail=QWidget();body=QVBoxLayout(detail);body.setContentsMargins(32,32,32,24);body.setSpacing(24)
        body.addWidget(label('관련 출고 상세 · 연결 검토','title'))
        body.addWidget(label('선택한 합성 내역만 확인하는 UI입니다. 실제 출고 상세·업무 처리 기능은 연결하지 않았습니다.','muted'))
        self.text=multiline_edit(read_only=True);body.addWidget(self.text,1)
        body.addWidget(button('‹ 마감 조회로 복귀',lambda:self.stack.setCurrentIndex(0)));apply_design(detail)
        self.stack.addWidget(detail);self.page.record_requested.connect(self.record)
    def record(self,record):
        from closing_ui.panels import FREIGHT_HEADERS,AJ_HEADERS
        freight=record.section=='freight';headers=FREIGHT_HEADERS if freight else AJ_HEADERS
        lines=['운송비 마감' if freight else 'AJ 파레트 마감','']
        lines.extend(caption+'  '+value for caption,value in zip(headers,record.values))
        lines.extend(['','확정 운임과 실제 지급·정산 완료는 별도입니다.' if freight else '문서 기재 수량과 실제 이동·전표 마감 완료는 별도입니다.',
            '원래 출고로 연결하는 규칙은 이번 UI에서 새로 정하지 않습니다.'])
        self.text.setPlainText('\n'.join(lines));self.stack.setCurrentIndex(1)

class ReviewWindow(QMainWindow):
    def __init__(self):
        super().__init__();self.setWindowTitle('업무돌이 · 새 UI 통합 검토 · 합성 시연 전용');self.resize(1920,1009)
        self.controllers={};self._closing=False
        specs=tuple(PageSpec(key,title,lambda k=key:Page(self.create(k))) for key,title in (
            ('reference','기준정보 · 시연'),('pallets','AJ·KPP · 시연'),('closing','마감·정산 · 시연'),
            ('calendar','달력 · 시연'),('journal','업무일지 · 시연'),('ocr','OCR · 배치 검토'),('settings','설정·백업 · 시연')))
        self.home=DesignHome(specs)
        self.menu=ReviewMenu((PageSpec('home','홈',lambda:Page(self.home)),*specs),navigation_mode='sidebar')
        self.menu.sidebar_layout.insertWidget(0,label('UI 검토용','section'))
        self.menu.route=self.route;self.home.requested.connect(self.menu.select)
        root=QWidget();layout=QVBoxLayout(root);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        banner=label('합성 시연 전용 · 실제 업무 기능과 별개 · 변경 내용은 종료하면 초기화됩니다. 출고 UI는 업무용 실행본에서 확인합니다.','warning')
        banner.setContentsMargins(24,8,24,8);apply_design(banner);layout.addWidget(banner);layout.addWidget(self.menu,1)
        self.setCentralWidget(root)
        self.menu.select('home')

    def create(self,key):
        if key=='reference':
            from reference_ui import ReferenceWorkspace
            page=ReferenceWorkspace(adapter(3,'MemoryReferencePorts'))
        elif key=='pallets':
            from pallet_ui import PalletWorkspace
            page=PalletWorkspace(adapter(5,'MemoryPalletPorts'))
        elif key=='closing':page=ClosingReview()
        elif key=='calendar':
            from calendar_ui import CalendarWorkspace
            page=CalendarWorkspace(adapter(7,'MemoryCalendarPorts'))
        elif key=='journal':
            from journal_ui import JournalWorkspace
            page=JournalWorkspace(adapter(8,'MemoryJournalPorts'))
        elif key=='ocr':
            from ocr_preview_ui import OcrPreviewWorkspace
            page=OcrPreviewWorkspace(load(9,'fixtures').synthetic_content())
        elif key=='settings':
            from settings_preview_ui import SettingsPreviewWorkspace
            page=SettingsPreviewWorkspace(load(10,'fixtures').synthetic_values())
        else:raise KeyError(key)
        self.controllers[key]=page;return page

    def leave(self,key,after,closing=False):
        view=self.controllers.get(key)
        if isinstance(view,ClosingReview):view=view.page
        if view is None:after();return
        if getattr(view,'dialog',None) is not None:return
        if key=='calendar' and view.editor is not None:view.editor.request_close(after)
        elif key in ('reference','pallets'):view.request_leave(after)
        elif key=='journal':
            (view.request_close if closing else view.request_leave)(after)
        else:after()

    def route(self,key,switch):
        if QApplication.activeModalWidget() is not None or self._closing:
            self.menu._sync_selection();return False
        if key==self.menu.current_key:return switch()
        moved=[]
        def after():moved.append(switch())
        self.leave(self.menu.current_key,after)
        if not moved:self.menu._sync_selection()
        return bool(moved and moved[0])

    def closeEvent(self,event):
        if self._closing:event.accept();return
        event.ignore()
        if QApplication.activeModalWidget() is not None:return
        keys=list(self.controllers)
        def next_page():
            if keys:self.leave(keys.pop(0),next_page,closing=True)
            else:self._closing=True;self.close()
        next_page()

def main():
    import argparse
    parser=argparse.ArgumentParser(description='합성 자료 전용 UI 검토')
    parser.add_argument('--verify-ui',type=Path);args=parser.parse_args()
    app=QApplication([]);window=ReviewWindow();window.showMaximized()
    if args.verify_ui:
        from verify import run
        run(app,window,args.verify_ui)
    return app.exec()
if __name__=='__main__':raise SystemExit(main())

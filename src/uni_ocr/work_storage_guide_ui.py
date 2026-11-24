"""Read-only storage guidance. Text tabs cannot write, migrate or restore data."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QTabWidget
import _uni_ui_library
from uni_ui.design import apply_design,label,multiline_edit,button,row
from work_storage_guide import StorageGuide


class StorageGuideDialog(QDialog):
    def __init__(self,parent,owners,*,settings_path=None):
        super().__init__(parent);self.guide=StorageGuide(owners,settings_path=settings_path)
        self.setWindowTitle('자료 보관 안내');self.setProperty('uniDesignDialogRoot',True);self.setMinimumSize(420,320)
        layout=QVBoxLayout(self);layout.addWidget(label('자료 보관 안내','section'))
        layout.addWidget(label('현재 저장 위치와 새 백업 기준입니다. 선택한 과거 백업의 실제 포함 자료는 백업 상세에서 확인하세요.','muted'))
        self.tabs=QTabWidget();self.pages={}
        for key,title in (('location','저장 위치'),('history','변경 이력'),('backup','백업 범위')):
            edit=multiline_edit(read_only=True);edit.setAccessibleName(title+' 안내');self.pages[key]=edit;self.tabs.addTab(edit,title)
        layout.addWidget(self.tabs,1)
        self.refresh_button=button('안내 새로고침',self.refresh);self.close_button=button('닫기',self.reject,icon_name='x')
        layout.addWidget(row(self.refresh_button,self.close_button));apply_design(self)
        area=self.screen().availableGeometry();self.resize(min(980,area.width()-48),min(740,area.height()-48));self.refresh()

    def refresh(self):
        self.pages['location'].setPlainText(self.guide.location_text());self.pages['history'].setPlainText(self.guide.history_text());self.pages['backup'].setPlainText(self.guide.backup_text())


def show_guide(parent,owners,*,settings_path=None):
    dialog=StorageGuideDialog(parent,owners,settings_path=settings_path)
    try:dialog.exec()
    finally:dialog.deleteLater()

"""Stage 2: actual shell + synthetic pages, without module controllers/storage."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src/uni_ocr'))

def audit(event, args):
    if event in ('sqlite3.connect', 'socket.connect'):
        raise RuntimeError('Shell preview does not use databases or network connections')

sys.addaudithook(audit)

from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QLineEdit, QCheckBox, QPushButton
from workdori_app import WorkdoriWindow, Page, PageSpec


def create_window():
    def factory(title):
        def create():
            page = QWidget(); layout = QVBoxLayout(page)
            layout.setContentsMargins(24,24,24,24); layout.setSpacing(16)
            layout.addWidget(QLabel(title + ' · 합성 화면'))
            layout.addWidget(QLabel('이번 검증은 홈·공통 메뉴만 대상입니다. 실제 업무 모듈은 실행하지 않았습니다.'))
            entry = QLineEdit('합성 입력 · 메뉴를 바꿨다가 돌아와 확인하세요.'); layout.addWidget(entry)
            gate = QCheckBox('합성 전환 보호 검사 · 체크한 동안 다른 메뉴로 이동하지 않음')
            layout.addWidget(gate); layout.addStretch()
            page.setStyleSheet('QWidget {background:#FFFFFF;color:#182230;font-size:14px;} QLineEdit {border:1px solid #718096;padding:8px;}')
            return Page(page, lambda: not gate.isChecked())
        return create
    window = WorkdoriWindow([PageSpec(key, title, factory(title)) for key, title in (
        ('shipping','출고도우미'), ('ocr','UniOCR'), ('journal','업무일지'), ('calendar','달력'))])
    window.setWindowTitle('업무돌이 · 2번 홈·공통 메뉴 시험')
    window.version.setText('2단계 · 합성 자료')
    backup = QPushButton('백업·복원')
    backup.clicked.connect(lambda: window.state.setText('합성 조작 확인 · 실제 백업·복원은 실행하지 않았습니다.'))
    window.footer.layout().insertWidget(1, backup)
    window.menu.select('home')
    return window


def main():
    app = QApplication([]); window = create_window(); window.showMaximized()
    return app.exec()


if __name__ == '__main__':
    raise SystemExit(main())

"""Review-only layout adapter. No database, network or persistent user settings."""
from argparse import ArgumentParser
from dataclasses import replace
from pathlib import Path
import os
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PROFILE = ROOT / '.local/calendar-space-v1/profile'
for key, part in (('LOCALAPPDATA', 'local'), ('APPDATA', 'roaming'), ('TEMP', 'temp'), ('TMP', 'temp')):
    folder = PROFILE / part
    folder.mkdir(parents=True, exist_ok=True)
    os.environ[key] = str(folder)


def isolate(event, args):
    if event in ('sqlite3.connect', 'socket.connect', 'socket.bind'):
        raise PermissionError('Calendar design preview does not open databases or network connections.')


sys.addaudithook(isolate)
sys.path.insert(0, str(ROOT / 'src/uni_ocr'))
import _uni_ui_library
from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QApplication, QWidget, QHBoxLayout, QVBoxLayout, QLabel, QPushButton, QMessageBox
from ui_layout import ElidingLabel
from uni_ui.workspace import THEMES
from work_calendar.page import CalendarPage
from work_calendar.store import Occurrence
from work_calendar.rules import Event, CalendarError, dates


def install_preview_fonts(app):
    # Explicit OS font registration avoids offscreen's missing Korean fallback.
    # It is process-local and is applied identically to before/after captures.
    for name in ('malgun.ttf', 'malgunbd.ttf', 'segoeui.ttf'):
        path = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts' / name
        if path.exists():
            QFontDatabase.addApplicationFont(str(path))
    font = QFont('Malgun Gothic'); font.setPixelSize(14); app.setFont(font)


class SyntheticRows:
    """Read-only RAM fixture using existing date projection, not a product store."""
    def __init__(self, count=30):
        self.rows = []
        for i in range(count):
            title = ('관련 자료와 전달 내용을 빠짐없이 확인하고 처리 결과를 원문 그대로 남기는 긴 일정 제목 · 합성' if i == 0
                     else f'합성 일정 {i + 1:02} · 자료 확인 및 업무 기록')
            body = ('합성 본문입니다. 실제 업무 자료가 아닙니다.\n'
                    '• 요청 자료 확인\n• 전달받은 내용 그대로 보존\n• 추가 확인 사항 정리\n\n') * (22 if i == 0 else 2)
            event = Event(title, '2026-11-15', body, kind='monthly' if i == 0 else 'once')
            self.rows.append(Occurrence(i+1, i+1, 1, '2026-11-15', event, i % 3 == 2,
                                       '2026-11-15T09:30:00+09:00' if i % 3 == 2 else ''))

    def occurrences(self, first, last):
        return [replace(row, date=value) for row in self.rows
                for value in dates(row.event, first, last, missing_day='last_day')]

    def blocked(self, *args, **kwargs):
        raise CalendarError('UI 시안입니다. 실제 저장·완료·삭제는 연결하지 않았습니다. 입력은 그대로 남아 있습니다.')

    add = change = remove = set_done = blocked


class SpacePreview(CalendarPage):
    """Changes only this prototype instance, never the imported source files."""
    def __init__(self, *, proposal=True, theme='dark', count=30):
        self.prototype_ready = False
        self.proposal = proposal
        self.compressed = False
        super().__init__(SyntheticRows(count))
        self.setWindowTitle('달력 공간 개선 시안 · 실제 저장 연결 없음')
        self.date.setDate(QDate(2026, 11, 15))
        self.apply_workspace_theme(THEMES[theme])
        self.prepare_preview()
        self.prototype_ready = True
        self.sync_density()
        if self.month_list.count():
            self.month_list.setCurrentRow(0)

    def prepare_preview(self):
        outer = self.layout()
        self.original_top = outer.takeAt(0).layout()
        self.original_nav = outer.takeAt(0).layout()
        self.title_label = self.findChild(QLabel, 'calendarTitle')
        self.header = QWidget(); self.header_box = QVBoxLayout(self.header)
        self.header_box.setContentsMargins(0, 0, 0, 0); self.header_box.setSpacing(8)
        self.header_box.addLayout(self.original_top); self.header_box.addLayout(self.original_nav)
        outer.insertWidget(0, self.header)
        self.compact_bar = QHBoxLayout(); self.compact_bar.setSpacing(5)
        self.compact_footer = QWidget(); bar = QHBoxLayout(self.compact_footer)
        bar.setContentsMargins(0, 0, 0, 0); bar.setSpacing(6)
        self.footer_text = ElidingLabel(''); self.footer_text.setObjectName('calendarStatus')
        self.info = QPushButton('안내'); self.info.setToolTip('완료 체크·저장·회차 보존 안내 전체 보기')
        self.info.clicked.connect(self.show_guide)
        bar.addWidget(self.footer_text, 1); bar.addWidget(self.info)
        outer.addWidget(self.compact_footer); self.compact_footer.hide()
        self.list_panel = self.month_side.widget(0); self.list_layout = self.list_panel.layout()
        self.list_caption = self.list_layout.itemAt(0).widget()
        self.compact_caption = ElidingLabel(''); self.compact_caption.setObjectName('calendarSection')
        self.list_layout.insertWidget(0, self.compact_caption); self.compact_caption.hide()
        self.detail_layout = self.month_detail.layout()
        self.detail_heading = self.detail_layout.itemAt(0).layout()
        self.detail_caption = self.detail_heading.itemAt(0).widget()
        self.detail_actions = self.detail_layout.itemAt(2).layout()
        self.base_style = self.styleSheet()

    @staticmethod
    def clear(layout):
        while layout.count(): layout.takeAt(0)

    def sync_text(self):
        if not self.prototype_ready: return
        value = self.date.date()
        rows = [row for row in self.rows if row.date == value.toString('yyyy-MM-dd')]
        if self.compressed:
            self.empty.setVisible(not rows)
        text = f'{value.month():02}.{value.day():02} · 미완료 {sum(not r.done for r in rows)} · 완료 {sum(r.done for r in rows)}'
        self.compact_caption.setText(text); self.compact_caption.setToolTip(self.day_heading.text())
        self.date.setToolTip(self.period.text())
        text = ('체크는 해당 회차만 · 원문과 완료 이력 보존'
                if self.status.text() == '이 기기에 저장 · 회차별 완료 기록을 보존합니다.' else self.status.text())
        self.footer_text.setText(text); self.footer_text.setToolTip(self.empty.text()+'\n'+self.status.text())
        self.footer_text.setStyleSheet(f'color:{self.theme.text if not self.status.property("failed") else "#ED737D"};')

    def show_guide(self):
        message = QMessageBox(self); message.setWindowTitle('달력 사용 안내 · 시안')
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.setText(self.empty.text()+'\n\n'+self.status.text()+'\n\n이 창은 UI 시안이며 실제 저장 기능은 연결하지 않았습니다.')
        message.setStyleSheet(self.theme.dialog_style()); message.exec()

    def sync_density(self):
        if not self.prototype_ready: return
        wanted = self.proposal and self.height() < 620
        if wanted == self.compressed:
            self.sync_text(); return
        self.compressed = wanted
        self.clear(self.header_box)
        for layout in (self.original_top, self.original_nav, self.compact_bar): self.clear(layout)
        if wanted:
            self.header_box.addLayout(self.compact_bar)
            for w in (self.title_label, self.previous, self.date, self.next, self.today): self.compact_bar.addWidget(w)
            self.compact_bar.addStretch()
            self.compact_bar.addWidget(self.mode); self.compact_bar.addWidget(self.new_button)
            self.period.hide()
            self.layout().setContentsMargins(8, 6, 8, 6); self.layout().setSpacing(6)
            self.date.setFixedWidth(130); self.mode.setFixedWidth(72)
            for w in (self.previous, self.next): w.setFixedWidth(28)
            self.today.setFixedWidth(42)
            self.list_layout.setContentsMargins(8, 6, 8, 6); self.list_layout.setSpacing(4)
            self.list_caption.hide(); self.day_heading.hide(); self.compact_caption.show()
            self.detail_layout.removeItem(self.detail_heading)
            self.detail_heading.removeWidget(self.detail_caption)
            self.detail_actions.insertWidget(0, self.detail_caption)
            self.detail_layout.setContentsMargins(8, 6, 8, 6); self.detail_layout.setSpacing(4)
            self.empty.hide(); self.status.hide(); self.compact_footer.show()
            self.setStyleSheet(self.base_style + f'''
QPushButton {{color:{self.theme.text};background:{self.theme.bar};min-height:24px;padding:3px 6px;}}
QPushButton#workspacePrimary {{color:#10244B;background:{self.theme.accent};}}
QDateEdit,QComboBox {{min-height:24px;padding:3px 6px;font-size:13px;}}
QLabel#calendarTitle {{font-size:20px;}}
QTextBrowser {{padding:4px;font-size:14px;}}
''')
        else:
            for w in (self.title_label,): self.original_top.addWidget(w)
            self.original_top.addStretch(); self.original_top.addWidget(self.mode); self.original_top.addWidget(self.new_button)
            for w in (self.previous, self.date, self.next, self.today): self.original_nav.addWidget(w)
            self.original_nav.addWidget(self.period, 1); self.period.show()
            self.header_box.addLayout(self.original_top); self.header_box.addLayout(self.original_nav)
            for w in (self.date, self.mode, self.previous, self.next, self.today):
                w.setMinimumWidth(0); w.setMaximumWidth(16777215)
            self.layout().setContentsMargins(16, 12, 16, 8); self.layout().setSpacing(8)
            self.list_layout.setContentsMargins(10, 8, 10, 8); self.list_layout.setSpacing(6)
            self.list_caption.show(); self.day_heading.show(); self.compact_caption.hide()
            self.detail_actions.removeWidget(self.detail_caption)
            self.detail_heading.insertWidget(0, self.detail_caption)
            self.detail_layout.insertLayout(0, self.detail_heading)
            self.detail_layout.setContentsMargins(12, 8, 12, 8); self.detail_layout.setSpacing(6)
            self.empty.show(); self.status.show(); self.compact_footer.hide(); self.setStyleSheet(self.base_style)
        self.sync_text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.prototype_ready: QTimer.singleShot(0, self.sync_density)

    def refresh(self, *args, **kwargs):
        result = super().refresh(*args, **kwargs)
        if self.prototype_ready: self.sync_text()
        return result

    def show_error(self, text):
        super().show_error(text)
        if self.prototype_ready: self.sync_text()

    def message(self, text):
        super().message(text)
        if self.prototype_ready: self.sync_text()


def main():
    parser = ArgumentParser()
    parser.add_argument('--before', action='store_true')
    parser.add_argument('--theme', choices=('dark', 'light'), default='dark')
    parser.add_argument('--size', choices=('wide', 'short', 'compact', 'minimum'), default='short')
    args = parser.parse_args()
    app = QApplication([]); install_preview_fonts(app)
    page = SpacePreview(proposal=not args.before, theme=args.theme)
    page.resize(*dict(wide=(1500,950), short=(1500,480), compact=(640,480), minimum=(1500,300))[args.size])
    page.show()
    return app.exec()


if __name__ == '__main__': raise SystemExit(main())

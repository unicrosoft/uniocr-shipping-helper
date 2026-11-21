"""Presentation-only calendar density. Never reads or writes a store."""
from PySide6.QtCore import QObject, Qt
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QMessageBox, QApplication
from ui_layout import ElidingLabel


DEFAULT_STATUS = '이 기기에 저장 · 회차별 완료 기록을 보존합니다.'


class CalendarDensity(QObject):
    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.compact = False
        self.has_visible_rows = False
        self.compact_row = QHBoxLayout()
        self.compact_row.setSpacing(5)
        self.caption = ElidingLabel('')
        self.caption.setObjectName('calendarSection')
        page.month_list_layout.insertWidget(0, self.caption)
        self.caption.hide()
        self.footer = QWidget()
        layout = QHBoxLayout(self.footer)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.status = ElidingLabel('')
        self.status.setObjectName('calendarStatus')
        self.info = QPushButton('안내')
        self.info.setAccessibleName('달력 안내 전문')
        self.info.clicked.connect(self.show_guide)
        layout.addWidget(self.status, 1)
        layout.addWidget(self.info)
        page.layout().addWidget(self.footer)
        self.footer.hide()
        self.widths = {w: (w.minimumWidth(), w.maximumWidth()) for w in
                       (page.date, page.mode, page.previous, page.next, page.today)}

    @staticmethod
    def clear(layout):
        while layout.count():
            layout.takeAt(0)

    def update(self):
        p = self.page
        compact = p.height() < 620
        if compact == self.compact:
            return
        focus = QApplication.focusWidget()
        self.compact = compact
        self.clear(p.header_layout)
        for layout in (p.top_row, p.nav_row, self.compact_row):
            self.clear(layout)
        if compact:
            p.header_layout.addLayout(self.compact_row)
            for widget in (p.title_label, p.previous, p.date, p.next, p.today):
                self.compact_row.addWidget(widget)
            self.compact_row.addStretch()
            self.compact_row.addWidget(p.mode)
            self.compact_row.addWidget(p.new_button)
            p.period.hide()
            p.layout().setContentsMargins(8, 6, 8, 6)
            p.layout().setSpacing(6)
            p.date.setFixedWidth(130)
            p.mode.setFixedWidth(72)
            p.previous.setFixedWidth(28)
            p.next.setFixedWidth(28)
            p.today.setFixedWidth(42)
            p.month_list_layout.setContentsMargins(8, 6, 8, 6)
            p.month_list_layout.setSpacing(4)
        else:
            p.top_row.addWidget(p.title_label)
            p.top_row.addStretch()
            p.top_row.addWidget(p.mode)
            p.top_row.addWidget(p.new_button)
            for widget in (p.previous, p.date, p.next, p.today):
                p.nav_row.addWidget(widget)
            p.nav_row.addWidget(p.period, 1)
            p.header_layout.addLayout(p.top_row)
            p.header_layout.addLayout(p.nav_row)
            p.period.show()
            p.layout().setContentsMargins(16, 12, 16, 8)
            p.layout().setSpacing(8)
            for widget, (minimum, maximum) in self.widths.items():
                widget.setMinimumWidth(minimum)
                widget.setMaximumWidth(maximum)
            p.month_list_layout.setContentsMargins(10, 8, 10, 8)
            p.month_list_layout.setSpacing(6)
        p.month_list_caption.setVisible(not compact)
        p.day_heading.setVisible(not compact)
        self.caption.setVisible(compact)
        p.month_detail.set_compact(compact)
        p.status.setVisible(not compact)
        self.footer.setVisible(compact)
        if p.property('commonCalendarDesign'):p._calendar_common_header_state=None
        p.update_style()
        self.sync_status()
        # Moving the same widgets never recreates the date editor or its input.
        if focus is not None and p.isAncestorOf(focus) and focus.isVisibleTo(p):
            focus.setFocus(Qt.FocusReason.OtherFocusReason)
        flow = ((p.previous, p.date, p.next, p.today, p.mode, p.new_button) if compact
                else (p.mode, p.new_button, p.previous, p.date, p.next, p.today))
        for first, second in zip(flow, flow[1:]):
            QWidget.setTabOrder(first, second)
        # Do not seed split sizes here: retain a user's legal manual ratio.

    def set_summary(self, date, pending, completed, has_visible_rows):
        self.has_visible_rows = has_visible_rows
        self.caption.setText(f'{date.month():02}.{date.day():02} · 미완료 {pending} · 완료 {completed}')
        self.caption.setToolTip(self.page.day_heading.text())
        self.caption.setAccessibleName(self.page.day_heading.text())
        self.page.date.setToolTip(self.page.period.text())
        self.sync_status()

    def sync_status(self):
        p = self.page
        p.empty.setVisible(not self.compact or not self.has_visible_rows)
        failed = bool(p.status.property('failed'))
        text = p.status.text()
        if text == DEFAULT_STATUS:
            text = (p.empty.text() if p.mode.currentData() == 'week'
                    else '체크는 해당 회차만 · 원문과 완료 이력 보존')
        self.status.setText(text)
        self.status.setAccessibleName(p.status.text())
        self.status.setToolTip(p.empty.text()+'\n'+p.status.text())
        self.status.setProperty('failed', failed)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.info.setText('오류 안내' if failed else '안내')
        self.info.setToolTip('안내와 오류 사유 전문 보기' if failed else '완료 체크·저장·회차 보존 안내 전체 보기')

    def show_guide(self):
        p = self.page
        box = QMessageBox(self.info.window())
        box.setOption(QMessageBox.Option.DontUseNativeDialog, True)
        box.setWindowTitle('달력 안내')
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(p.empty.text()+'\n\n'+p.status.text())
        box.setPalette(p.theme.palette())
        box.setStyleSheet(p.theme.dialog_style())
        if p.property('commonCalendarDesign'):
            from uni_ui.design import apply_design
            box.setProperty('uniDesignDialogRoot',True);box.setStyleSheet('');apply_design(box)
            box.setStyleSheet(box.styleSheet()+'\nQMessageBox QLabel {font-size:20px;} QMessageBox QPushButton {min-height:30px;}')
        box.exec()

    def style(self):
        if not self.compact:
            return ''
        theme = self.page.theme
        return f'''
QPushButton {{color:{theme.text};background:{theme.bar};min-height:24px;padding:3px 6px;}}
QPushButton:disabled {{color:{theme.muted};}}
QPushButton#workspacePrimary {{color:#10244B;background:{theme.accent};}}
QPushButton#workspacePrimary:disabled {{color:{theme.muted};background:{theme.bar};}}
QDateEdit,QComboBox {{min-height:24px;padding:3px 6px;font-size:13px;}}
QLabel#calendarTitle {{font-size:20px;}}
QTextBrowser {{padding:4px;font-size:14px;}}
'''

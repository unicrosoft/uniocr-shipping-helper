"""Synthetic, memory-only inquiry layout proposal. No product imports or DB."""
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (QApplication, QWidget, QDialog, QVBoxLayout,
    QHBoxLayout, QGridLayout, QSplitter, QLabel, QPushButton, QComboBox,
    QLineEdit, QPlainTextEdit, QScrollArea, QFrame, QCheckBox, QMessageBox,
    QListWidget, QListWidgetItem, QStyledItemDelegate, QStyle, QStyleOptionViewItem, QSizePolicy)

AUDIT = {'database_attempts': 0, 'network_attempts': 0}
def audit(event, args):
    if event == 'sqlite3.connect':
        AUDIT['database_attempts'] += 1
        raise PermissionError('UI prototype does not open databases')
    if event in {'socket.connect', 'socket.connect_ex', 'socket.getaddrinfo', 'socket.bind', 'socket.sendto'}:
        AUDIT['network_attempts'] += 1
        raise PermissionError('UI prototype is offline')
sys.addaudithook(audit)

def install_fonts(app):
    for path in ('C:/Windows/Fonts/malgun.ttf', 'C:/Windows/Fonts/malgunbd.ttf'):
        assert QFontDatabase.addApplicationFont(path) >= 0, path
    font = QFont('Malgun Gothic'); font.setPixelSize(14); app.setFont(font)

def label(text, name=''):
    w = QLabel(text); w.setWordWrap(True); w.setObjectName(name)
    w.setMinimumWidth(0)
    return w

def button(text, callback=None):
    w = QPushButton(text)
    if callback: w.clicked.connect(callback)
    return w

def combo(values):
    w = QComboBox(); w.addItems(values); w.setMinimumWidth(0)
    return w

def scroll(widget):
    w = QScrollArea(); w.setWidgetResizable(True); w.setWidget(widget)
    w.setFrameShape(QFrame.Shape.NoFrame); return w

class StatusDelegate(QStyledItemDelegate):
    def paint(self, painter, option, index):
        from PySide6.QtGui import QColor, QPen
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        if index.data(Qt.ItemDataRole.UserRole):
            painter.save(); painter.fillRect(option.rect, index.data(Qt.ItemDataRole.BackgroundRole))
            painter.setPen(option.palette.text().color()); painter.setFont(option.font)
            painter.drawText(option.rect.adjusted(9, 10, -9, -8), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                             index.data(Qt.ItemDataRole.DisplayRole))
            if selected:
                painter.setPen(QPen(QColor('#699BF7'), 2)); painter.drawRect(option.rect.adjusted(1, 1, -1, -1))
            painter.restore(); return
        copied = QStyleOptionViewItem(option)
        if selected and index.data(Qt.ItemDataRole.UserRole):
            copied.state &= ~QStyle.StateFlag.State_Selected
        super().paint(painter, copied, index)
        if selected:
            painter.save(); painter.setPen(QPen(QColor('#699BF7'), 2))
            painter.drawRect(option.rect.adjusted(1, 1, -1, -1)); painter.restore()

class ConditionSummary(QLabel):
    def __init__(self):
        super().__init__(); self.full_text = ''; self.setObjectName('muted')
        self.setMinimumWidth(0); self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    def set_summary(self, text):
        self.full_text = text; self.setToolTip(text); self.elide()
    def elide(self): self.setText(self.fontMetrics().elidedText(self.full_text, Qt.TextElideMode.ElideRight, max(1, self.width())))
    def resizeEvent(self, event): super().resizeEvent(event); self.elide()

class MemoryEditor(QDialog):
    """Existing modal editor boundary represented for input-protection QA only."""
    def __init__(self, owner):
        super().__init__(owner); self.owner = owner; self.setModal(True); self.force_close = False
        self.setWindowTitle('출고 수정 입력 보호 · 합성 메모 시연')
        layout = QVBoxLayout(self); layout.addWidget(label('기존 출고 수정창 연결 자리 · 합성 메모로 입력 보호만 시연', 'muted'))
        self.memo = QPlainTextEdit(); self.memo.setMinimumHeight(100); layout.addWidget(self.memo)
        layout.addWidget(button('취소', self.close)); self.resize(500, 240)
    def closeEvent(self, event):
        if self.force_close or self.owner.confirm_leave(): event.accept()
        else: event.ignore()
    def reject(self): self.close()

class Preview(QWidget):
    def __init__(self, theme='light', variant='separate'):
        super().__init__()
        self.theme = theme; self.variant = variant; self.dirty = False; self.closed_for_test = False
        self.setWindowTitle('전체 조회 공간 개선 시안 · 합성 자료 · 저장하지 않음')
        self.setMinimumSize(640, 430)
        self.root = QVBoxLayout(self); self.root.setContentsMargins(10, 6, 10, 6); self.root.setSpacing(4)
        appbar = QHBoxLayout(); appbar.addWidget(label('업무돌이', 'brand'))
        for name in ('홈', '출고도우미', 'UniOCR', '업무일지', '달력'):
            b = button(name); b.setObjectName('active' if name == '출고도우미' else 'nav'); appbar.addWidget(b)
        appbar.addStretch(); self.theme_button = button('다크' if theme == 'light' else '라이트', self.toggle_theme)
        appbar.addWidget(self.theme_button); self.root.addLayout(appbar)
        nav = QHBoxLayout(); nav.addWidget(label('출고도우미', 'section'))
        nav.addWidget(button('일력')); nav.addWidget(button('전체 출고')); nav.addWidget(combo(['세부 조회', '배차 대기', '배차 접수', '배차 완료', '배송 완료']))
        nav.addStretch(); nav.addWidget(button('+ 출고 등록')); nav.addWidget(button('도구')); self.root.addLayout(nav)
        calendar = QHBoxLayout(); calendar.addWidget(button('<')); calendar.addWidget(button('2034.06.21'))
        calendar.addWidget(button('>')); calendar.addWidget(button('오늘')); calendar.addStretch()
        calendar.addWidget(label('합성 자료 · UI 시안', 'muted')); self.root.addLayout(calendar)
        summary = QHBoxLayout(); self.applied = ConditionSummary(); summary.addWidget(self.applied, 1)
        self.filter_button = button('조회 조건…' if variant == 'separate' else '조회 조건 펼치기', self.toggle_filters)
        summary.addWidget(self.filter_button); summary.addWidget(button('증빙 연속 검수', self.existing_action)); self.root.addLayout(summary)
        self.filter_panel = self.make_filters()
        self.filter_dialog = None
        if variant == 'inline':
            self.inline_box = scroll(self.filter_panel); self.inline_box.setMaximumHeight(150)
            self.inline_box.setMinimumHeight(100); self.root.addWidget(self.inline_box); self.inline_box.hide()
        else:
            self.filter_panel.hide()
        bar = QHBoxLayout(); self.search = QLineEdit(); self.search.setPlaceholderText('거래처·품목·장소 검색')
        bar.addWidget(self.search, 1); self.status = combo(['상태 전체', '진행 중', '완료', '취소'])
        bar.addWidget(self.status); self.scope = combo(['모든 일정', '일력 선택일', '일정 미정']); bar.addWidget(self.scope)
        self.root.addLayout(bar)
        self.splitter = QSplitter(Qt.Orientation.Horizontal); self.splitter.setChildrenCollapsible(False)
        self.left = QWidget(); left = QVBoxLayout(self.left); left.setContentsMargins(0, 0, 0, 0); left.setSpacing(5)
        pager = QHBoxLayout(); pager.addWidget(label('1–3 / 3건')); self.previous = button('‹'); self.previous.setEnabled(False)
        self.next = button('›'); self.next.setEnabled(False)
        pager.addWidget(self.previous); pager.addWidget(self.next); left.addLayout(pager)
        self.records = QListWidget(); self.records.setMinimumWidth(160)
        self.records.setItemDelegate(StatusDelegate(self.records))
        for text, role in [('★ 합성 거래처 A\n06/21 상차 · 19박스\n증빙 확인 필요 · OCR 확인 대기', 'warning'),
                           ('합성 거래처 B\n06/22 방문 · 4박스\n수량 확인 대기', ''),
                           ('합성 거래처 C\n06/20 하차 · 8박스\n전체 처리 완료', 'complete')]:
            item = QListWidgetItem(text); item.setData(Qt.ItemDataRole.UserRole, role); self.records.addItem(item)
        self.records.setCurrentRow(0); left.addWidget(self.records, 1); self.splitter.addWidget(self.left)
        self.right = QWidget(); right = QVBoxLayout(self.right); right.setContentsMargins(4, 0, 0, 0); right.setSpacing(5)
        tabs = QHBoxLayout(); self.detail_button = button('출고 상세', lambda: self.show_section(False)); self.work_button = button('업무 처리 · 0/5', lambda: self.show_section(True))
        tabs.addWidget(self.detail_button); tabs.addWidget(self.work_button); right.addLayout(tabs)
        self.detail = QWidget(); detail = QVBoxLayout(self.detail); detail.setContentsMargins(8, 8, 8, 8); detail.setSpacing(8)
        detail.addWidget(label('합성 거래처 A', 'customer'))
        detail.addWidget(label('특이사항 · 운송 조건', 'section'))
        detail.addWidget(label('합성 원문: 도착 전 연락 바랍니다.\n파레트 전표 전달 필요. 오후 상차 후 익일 오전 하차 요청.', 'instructions'))
        dates = QGridLayout(); dates.addWidget(label('상차 예정', 'muted'), 0, 0); dates.addWidget(label('하차 예정', 'muted'), 0, 1)
        dates.addWidget(label('2034-06-21 · 11:00'), 1, 0); dates.addWidget(label('2034-06-22 · 시간 미정'), 1, 1)
        dates.addWidget(label('충북 음성군 합성로 1'), 2, 0); dates.addWidget(label('서울 합성로 2 · 합성 물류센터'), 2, 1); detail.addLayout(dates)
        detail.addWidget(label('화물 종류 확인 필요  |  19박스', 'section'))
        detail.addWidget(label('세부 품목·규격 >   /   배차 판단 근거 >', 'muted'))
        detail.addWidget(label('자유 메모 · 기존과 같은 읽기 전용 표시', 'section'))
        memo_display = QPlainTextEdit('합성 저장 메모 · 수정은 기존 출고 수정창에서 처리')
        memo_display.setReadOnly(True); memo_display.setMinimumHeight(90); detail.addWidget(memo_display)
        self.editor = MemoryEditor(self); self.memo = self.editor.memo; self.memo.textChanged.connect(self.mark_dirty)
        detail.addStretch(); self.detail_scroll = scroll(self.detail); right.addWidget(self.detail_scroll, 1)
        self.work = QWidget(); work = QVBoxLayout(self.work)
        work.addWidget(label('기존 업무 체크리스트', 'section'))
        for text in ('출고요청서 공유', '물품 및 수량 확인', '배차 접수', '영수증 처리', '전표 마감'):
            check = QCheckBox(text); check.setEnabled(False); work.addWidget(check)
        work.addWidget(label('업무 판정·완료 저장은 기존 제품 기능을 연결할 자리입니다.', 'muted')); work.addStretch()
        self.work_scroll = scroll(self.work); right.addWidget(self.work_scroll, 1); self.work_scroll.hide()
        bottom = QHBoxLayout(); self.dirty_label = label('저장된 정보 보기', 'muted'); bottom.addWidget(self.dirty_label, 1)
        bottom.addWidget(button('수정', self.editor.show))
        self.review = button('원본·요청서 검수', self.existing_action); bottom.addWidget(self.review); right.addLayout(bottom)
        self.splitter.addWidget(self.right); self.splitter.setSizes([400, 600]); self.root.addWidget(self.splitter, 1)
        self.footer = label('UI 시안 · 메모리 전용 · 실제 업무 데이터 연결 없음', 'muted'); self.root.addWidget(self.footer)
        self.records.currentRowChanged.connect(self.select_record)
        self.prior_row = 0; self.update_summary(); self.apply_theme()

    def make_filters(self):
        panel = QFrame(); panel.setObjectName('filters'); outer = QVBoxLayout(panel); outer.setContentsMargins(10, 8, 10, 8)
        outer.addWidget(label('조회 조건', 'section')); grid = QGridLayout(); self.filters = {}
        entries = [('날짜 기준', ['상차 예정일', '하차 예정일', '방문 예정일', '등록일', '배차 접수일', '배차 완료일', '배송 완료일']),
                   ('기간', ['전체 기간', '오늘', '이번 주', '이번 달', '지난달', '사용자 지정']), ('회사', ['회사 전체', '합성 회사 A', '합성 회사 B']),
                   ('배차 수단', ['배차 수단 전체', '미지정', '제이엘', '고쏙', '해당 없음']), ('출고 유형', ['출고 유형 전체', '일반 출고', '방문출고']),
                   ('정렬', ['출고 예정일순 · 최근', '최근 등록순', '오래된 등록순', '상차시간순', '하차 요청시간순', '배차 접수일순', '배차 완료일순', '배송 완료일순'])]
        for i, (title, values) in enumerate(entries):
            field = QWidget(); layout = QVBoxLayout(field); layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(3)
            layout.addWidget(label(title, 'muted')); c = combo(values); self.filters[title] = c; layout.addWidget(c)
            c.currentTextChanged.connect(self.update_summary); grid.addWidget(field, i // 2, i % 2)
        outer.addLayout(grid)
        self.start = QLineEdit('2034.06.01'); self.end = QLineEdit('2034.06.30')
        self.custom = QWidget(); row = QHBoxLayout(self.custom); row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(label('기간')); row.addWidget(self.start); row.addWidget(label('~')); row.addWidget(self.end)
        outer.addWidget(self.custom); self.custom.hide()
        self.filters['기간'].currentTextChanged.connect(lambda text: self.custom.setVisible(text == '사용자 지정'))
        self.proof = QCheckBox('증빙 확인 필요만'); self.unreviewed = QCheckBox('미검토 요청서만')
        row = QHBoxLayout(); row.addWidget(self.proof); row.addWidget(self.unreviewed); outer.addLayout(row)
        self.proof.toggled.connect(self.update_summary); self.unreviewed.toggled.connect(self.update_summary)
        outer.addWidget(label('선택 즉시 조회 반영 · 닫아도 조건 유지\n미저장 입력이 있으면 기존 확인 절차를 먼저 거칩니다.', 'muted'))
        return panel

    def update_summary(self, *_):
        if not hasattr(self, 'applied') or not hasattr(self, 'filters'): return
        values = [self.filters[name].currentText() for name in ('날짜 기준', '기간', '회사', '배차 수단', '출고 유형', '정렬') if name in self.filters]
        if hasattr(self, 'start') and self.filters['기간'].currentText() == '사용자 지정':
            values.append(self.start.text() + ' ~ ' + self.end.text())
        if hasattr(self, 'proof') and self.proof.isChecked(): values.append('증빙 확인 필요만')
        if hasattr(self, 'unreviewed') and self.unreviewed.isChecked(): values.append('미검토만')
        self.applied.set_summary(' · '.join(values))

    def toggle_filters(self):
        if self.variant == 'inline':
            self.inline_box.setVisible(not self.inline_box.isVisible())
            self.filter_button.setText('조회 조건 접기' if self.inline_box.isVisible() else '조회 조건 펼치기')
            return
        if self.filter_dialog is None:
            self.filter_dialog = QDialog(self); self.filter_dialog.setWindowTitle('조회 조건 · UI 시안')
            layout = QVBoxLayout(self.filter_dialog); self.filter_panel.show(); layout.addWidget(scroll(self.filter_panel), 1)
            self.filter_close = button('닫기', self.filter_dialog.hide); layout.addWidget(self.filter_close, alignment=Qt.AlignmentFlag.AlignRight)
        self.filter_dialog.resize(min(680, self.width()-40), min(430, self.height()-24))
        self.filter_dialog.show()

    def show_section(self, work):
        self.detail_scroll.setVisible(not work); self.work_scroll.setVisible(work)
    def mark_dirty(self):
        self.dirty = True; self.dirty_label.setText('미저장 메모 · 입력 유지 중')
    def confirm_leave(self):
        if not self.dirty: return True
        box = QMessageBox(self); box.setWindowTitle('미저장 메모')
        box.setText('작성 중인 메모가 있습니다. 시안을 이동하면 이 메모를 버립니다.')
        keep = box.addButton('계속 편집', QMessageBox.ButtonRole.RejectRole)
        discard = box.addButton('메모 버리고 이동', QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(keep); box.exec(); return box.clickedButton() is discard
    def select_record(self, row):
        if row == self.prior_row: return
        if not self.confirm_leave():
            self.records.blockSignals(True); self.records.setCurrentRow(self.prior_row); self.records.blockSignals(False); return
        self.prior_row = row; self.memo.clear(); self.dirty = False; self.dirty_label.setText('저장된 정보 보기')
    def closeEvent(self, event):
        if self.closed_for_test or self.confirm_leave(): event.accept()
        else: event.ignore()
    def existing_action(self):
        self.footer.setText('시안: 기존 검수 진입점 연결 예정 · 자동 저장·OCR·완료·이동 없음')
    def toggle_theme(self):
        self.theme = 'dark' if self.theme == 'light' else 'light'; self.apply_theme()
    def apply_theme(self):
        dark = self.theme == 'dark'
        bg, surface, text, muted, border, selected = ('#171B23','#222733','#F1F3F8','#B9C1D1','#414C5D','#253B60') if dark else ('#F4F5F9','#FFFFFF','#202733','#5D6778','#D6DCE6','#E8EFFF')
        self.setStyleSheet(f'''
        QWidget {{font-family:"Malgun Gothic";font-size:14px;color:{text};background:{bg};}}
        QLabel {{background:transparent;}} QLabel#muted {{color:{muted};font-size:12px;}}
        QLabel#brand,QLabel#section {{font-weight:600;}} QLabel#customer {{font-size:56px;font-weight:700;}}
        QPushButton,QComboBox,QLineEdit {{background:{surface};border:1px solid {border};border-radius:5px;padding:5px 8px;min-height:22px;}}
        QPushButton#nav {{border:0;padding:2px 8px;min-height:18px;}} QPushButton#active {{border-color:#699BF7;padding:2px 8px;min-height:18px;}}
        QPushButton:focus,QLineEdit:focus,QPlainTextEdit:focus {{border:2px solid #699BF7;}}
        QScrollArea,QListWidget {{border:0;background:{surface};}} QPlainTextEdit {{background:{surface};border:1px solid {border};}}
        QListWidget::item {{padding:12px 7px;border-bottom:1px solid {border};}}
        QListWidget::item:selected {{background:{selected};border:2px solid #699BF7;}}
        QFrame#filters {{border:1px solid {border};background:{surface};}}
        QLabel#instructions {{background:{selected};padding:10px;border-left:3px solid #699BF7;}}
        QSplitter::handle {{background:{border};width:5px;}}
        QPushButton:disabled {{color:{muted};}}''')
        from PySide6.QtGui import QColor
        for i in range(self.records.count()):
            item = self.records.item(i); role = item.data(Qt.ItemDataRole.UserRole)
            if role == 'warning': item.setBackground(QColor('#514725' if dark else '#FFF3C4'))
            elif role == 'complete': item.setBackground(QColor('#343A45' if dark else '#E8EAEE'))
        self.theme_button.setText('라이트' if dark else '다크')

if __name__ == '__main__':
    app = QApplication([]); install_fonts(app)
    w = Preview(); w.resize(960, 510); w.show(); sys.exit(app.exec())

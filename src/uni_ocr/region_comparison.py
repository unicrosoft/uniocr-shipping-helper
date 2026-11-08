"""Review raw region OCR candidates without changing the page or clipboard."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor, QTextCharFormat, QColor
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QVBoxLayout, QLabel,
                               QPlainTextEdit, QPushButton, QSplitter, QWidget, QTabWidget, QTextEdit)
from core import selection_text
from region import box, intersects
from text_difference import compare_texts


COLORS = {'changed': ('#fef3c7', '#78350f'),
          'added': ('#dcfce7', '#14532d'), 'missing': ('#ffe4e6', '#881337')}


def highlight(editor, marks):
    selections=[]
    for mark in marks:
        selection=QTextEdit.ExtraSelection()
        selection.cursor=QTextCursor(editor.document())
        selection.cursor.setPosition(mark.start)
        selection.cursor.setPosition(mark.end,QTextCursor.MoveMode.KeepAnchor)
        style=QTextCharFormat()
        background,foreground=COLORS[mark.kind]
        style.setBackground(QColor(background));style.setForeground(QColor(foreground))
        style.setFontStrikeOut(mark.kind=='missing')
        style.setFontUnderline(mark.kind=='changed')
        selection.format=style
        selections.append(selection)
    editor.setExtraSelections(selections)


def region_text(words, bounds):
    """Use geometry, not mutable word indices, for the preserved first OCR."""
    return selection_text([word for word in words if intersects(box(word), bounds)])


class RegionComparison(QDialog):
    def __init__(self, parent, existing, original, result, *, copy_owner=None):
        super().__init__(parent)
        copy_owner = parent if copy_owner is None else copy_owner
        self.copy_text = copy_owner.copy_text
        self.setWindowTitle('영역 재인식 전후 비교')
        self.before_text = selection_text([word for i, word in enumerate(existing) if i in result.removed])
        self.original_text = region_text(original, result.bounds)
        self.candidate_text = selection_text(result.words)
        layout = QVBoxLayout(self)
        note = QLabel('이 영역의 적용 전 결과와 재인식 후보를 비교하세요. 후보는 자동 적용되지 않습니다. '
                      '적용해도 처음 OCR은 메모리에 보존하며, 더블클릭·Ctrl+C는 채택한 OCR 원문을 복사합니다.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.legend = QLabel('<span style="background:#fef3c7;color:#78350f">변경 · 밑줄</span>　'
                             '<span style="background:#dcfce7;color:#14532d">추가 · 후보에만</span>　'
                             '<span style="background:#ffe4e6;color:#881337">누락 · 후보에서 사라짐 · 취소선</span>')
        self.legend.setWordWrap(True)
        self.legend.setToolTip('색은 문자열의 차이이며 정답 판정이 아닙니다. 긴 반복 구간은 여러 글자가 함께 표시될 수 있습니다. 원문과 복사 내용은 바뀌지 않습니다.')
        layout.addWidget(self.legend)
        self.difference_summary = QLabel()
        self.difference_summary.setWordWrap(True)
        self.difference_summary.setAccessibleName('현재 비교 기준과 변경·추가·누락 글자 수')
        layout.addWidget(self.difference_summary)
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        tabs = QTabWidget()
        self.before_tabs = tabs
        before, self.before_editor, self.copy_before = self.pane('적용 전 현재 OCR', self.before_text, '적용 전 결과 복사')
        original_pane, self.original_editor, self.copy_original = self.pane('처음 OCR · 보존본', self.original_text, '처음 OCR 복사')
        tabs.addTab(before, '적용 전')
        tabs.addTab(original_pane, '처음 OCR · 보존본')
        candidate, self.candidate_editor, self.copy_candidate = self.pane('영역 재인식 후보', self.candidate_text, '재인식 후보 별도 복사')
        self.splitter.addWidget(tabs)
        self.splitter.addWidget(candidate)
        self.splitter.setChildrenCollapsible(False)
        layout.addWidget(self.splitter, 1)
        self.comparisons = {}
        tabs.currentChanged.connect(self.show_differences)
        self.show_differences(0)
        self.notice = QLabel('Ctrl+C: 적용 전 결과 복사 · 후보 복사는 별도 버튼을 누르세요.')
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        copy_owner.copy_status.connect(self.notice.setText)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.apply_button = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        self.apply_button.setText('이 영역 후보 적용')
        self.cancel_button = self.buttons.button(QDialogButtonBox.StandardButton.Cancel)
        self.cancel_button.setText('적용 전 유지')
        # Opening the comparison and pressing Enter must not silently apply it.
        self.apply_button.setAutoDefault(False)
        self.cancel_button.setDefault(True)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.original_copy_shortcut = QShortcut(QKeySequence('Ctrl+C'), self)
        self.original_copy_shortcut.activated.connect(lambda: self.copy_text(self.before_text))
        available = parent.screen().availableGeometry()
        self.resize(min(760, available.width()-24), min(600, available.height()-40))

    def show_differences(self, index):
        value = self.before_text if index==0 else self.original_text
        if value not in self.comparisons:
            self.comparisons[value] = compare_texts(value,self.candidate_text)
        difference = self.comparisons[value]
        highlight(self.before_editor if index==0 else self.original_editor,difference.before)
        highlight(self.candidate_editor,difference.after)
        base = '적용 전' if index==0 else '처음 OCR · 보존본'
        self.difference_summary.setText(f'비교 기준: {base} · 변경 {difference.changed} · 추가 {difference.added} · 누락 {difference.missing}글자'
                                        ' (공백·줄바꿈 포함)')

    def pane(self, title, value, button_title):
        pane = QWidget()
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.addWidget(QLabel(title))
        editor = QPlainTextEdit(value)
        editor.setAccessibleName(title)
        editor.setPlaceholderText('인식된 글자가 없습니다.')
        editor.setReadOnly(True)
        editor.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
        editor.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        editor.setMinimumHeight(45)
        layout.addWidget(editor, 1)
        button = QPushButton(button_title)
        button.setEnabled(bool(value))
        button.setAutoDefault(False)
        button.clicked.connect(lambda: self.copy_text(value))
        layout.addWidget(button)
        return pane, editor, button

    def resizeEvent(self, event):
        if hasattr(self, 'splitter'):
            self.splitter.setOrientation(Qt.Orientation.Horizontal if self.width() >= 700 else Qt.Orientation.Vertical)
        super().resizeEvent(event)

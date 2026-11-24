"""Wheel input edits only an explicitly focused value control, using Qt events."""
import pytest
import time
from PySide6.QtCore import QDate, QDateTime, QPoint, QPointF, QTime, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication, QComboBox, QDateEdit, QDateTimeEdit, QDoubleSpinBox,
    QPushButton, QScrollArea, QSpinBox, QTimeEdit, QVBoxLayout, QWidget,
    QListWidget, QPlainTextEdit,
)
from uni_ui.design import apply_design


def wheel(target, delta=-120):
    point = target.rect().center()
    # Deliver through the window, so Qt performs real hit testing and parent
    # propagation; direct sendEvent(lineEdit, ...) omits those native steps.
    top = target.window()  # Keep Qt's private popup wrapper alive during dispatch.
    window = top.windowHandle()
    global_point = target.mapToGlobal(point)
    event = QWheelEvent(QPointF(window.mapFromGlobal(global_point)), QPointF(global_point),
                        QPoint(), QPoint(0, delta), Qt.MouseButton.NoButton,
                        Qt.KeyboardModifier.NoModifier, Qt.ScrollPhase.NoScrollPhase, False)
    QApplication.sendEvent(window, event)


def control(kind):
    if kind == 'combo':
        widget = QComboBox(); widget.addItems(['첫째', '둘째', '셋째', '넷째'])
        widget.setCurrentIndex(1)
        return widget, widget.currentIndex, widget.currentIndexChanged
    if kind == 'editable-combo':
        widget, value, signal = control('combo'); widget.setEditable(True)
        return widget, value, signal
    if kind in ('integer', 'decimal'):
        widget = QSpinBox() if kind == 'integer' else QDoubleSpinBox()
        widget.setRange(0, 100); widget.setValue(20)
        return widget, widget.value, widget.valueChanged
    if kind == 'date':
        widget = QDateEdit(QDate(2026, 11, 23))
        widget.setCurrentSection(QDateEdit.Section.DaySection)
        return widget, widget.date, widget.dateChanged
    if kind == 'time':
        widget = QTimeEdit(QTime(13, 30))
        widget.setCurrentSection(QTimeEdit.Section.MinuteSection)
        return widget, widget.time, widget.timeChanged
    widget = QDateTimeEdit(QDateTime(QDate(2026, 11, 23), QTime(13, 30)))
    widget.setCurrentSection(QDateTimeEdit.Section.MinuteSection)
    return widget, widget.dateTime, widget.dateTimeChanged


def show(qapp, widget, *, styled=True):
    root = QWidget(); layout = QVBoxLayout(root)
    other = QPushButton('다른 조작'); layout.addWidget(other); layout.addWidget(widget)
    if styled: apply_design(root)
    root.resize(600, 240); root.show(); root.activateWindow(); qapp.processEvents()
    assert QTest.qWaitForWindowExposed(root)
    other.setFocus(); qapp.processEvents()
    return root, other


@pytest.mark.parametrize('kind', ['combo', 'editable-combo', 'integer', 'decimal', 'date', 'time', 'datetime'])
def test_hover_does_not_change_value_or_emit_save_signals(qapp, kind):
    widget, value, signal = control(kind); root, other = show(qapp, widget)
    try:
        changed=[]; signal.connect(lambda *_:changed.append(True)); before=value()
        QTest.mouseMove(widget, widget.rect().center()); wheel(widget); qapp.processEvents()
        assert value() == before and not changed
        assert other.hasFocus() and not widget.hasFocus()
    finally: root.close()


@pytest.mark.parametrize('kind', ['combo', 'editable-combo', 'integer', 'decimal', 'date', 'time', 'datetime'])
def test_click_or_tab_focus_allows_wheel_and_leaving_blocks_it(qapp, kind):
    widget, value, signal = control(kind); root, other = show(qapp, widget)
    try:
        target=widget.lineEdit() if hasattr(widget, 'lineEdit') and widget.lineEdit() else widget
        # Tab is an explicit selection too; no mouse-only requirement.
        QTest.keyClick(other, Qt.Key.Key_Tab); qapp.processEvents()
        assert widget.hasFocus() or target.hasFocus()
        before=value(); wheel(widget); assert value()!=before
        other.setFocus(); qapp.processEvents(); before=value(); wheel(widget)
        assert value()==before
        QTest.mouseClick(target, Qt.MouseButton.LeftButton, pos=target.rect().center())
        qapp.processEvents()
        if isinstance(widget, QComboBox):widget.hidePopup()
        elif isinstance(widget, QTimeEdit):widget.setCurrentSection(QTimeEdit.Section.MinuteSection)
        elif isinstance(widget, QDateTimeEdit):widget.setCurrentSection(QDateTimeEdit.Section.DaySection)
        qapp.processEvents(); before=value(); wheel(target)
        assert value()!=before
    finally: root.close()


def test_unfocused_control_passes_wheel_to_surrounding_scroll(qapp):
    root=QWidget(); layout=QVBoxLayout(root); other=QPushButton('화면 선택'); layout.addWidget(other)
    area=QScrollArea(); area.setWidgetResizable(True); layout.addWidget(area)
    content=QWidget(); body=QVBoxLayout(content); box=QComboBox(); box.addItems(['하나','둘','셋'])
    box.setCurrentIndex(1); body.addWidget(box); body.addStretch(); content.setMinimumHeight(1800); area.setWidget(content)
    apply_design(root); root.resize(600,400); root.show(); root.activateWindow(); qapp.processEvents()
    try:
        other.setFocus(); qapp.processEvents(); wheel(box); qapp.processEvents()
        assert box.currentIndex()==1 and area.verticalScrollBar().value()>0
    finally:root.close()


def test_lazy_children_are_protected_and_other_windows_unchanged(qapp):
    root=QWidget(); layout=QVBoxLayout(root); other=QPushButton('선택');layout.addWidget(other)
    apply_design(root); apply_design(root)
    box, value, signal=control('combo'); layout.addWidget(box)
    root.show();root.activateWindow();qapp.processEvents();other.setFocus();qapp.processEvents()
    try:
        before=value();wheel(box);assert value()==before
        untouched,_,_=control('combo'); policy=untouched.focusPolicy()
        raw,button=show(qapp,untouched,styled=False)
        try:
            assert untouched.focusPolicy()==policy
            previous=untouched.currentIndex();wheel(untouched)
            assert untouched.currentIndex()!=previous
        finally:raw.close()
    finally:root.close()


def test_disabled_readonly_and_keyboard_input_keep_native_rules(qapp):
    widget, value, signal=control('integer');root, other=show(qapp,widget)
    try:
        widget.setFocus();qapp.processEvents();before=value()
        QTest.keyClick(widget,Qt.Key.Key_Up);assert value()==before+1
        widget.setReadOnly(True);before=value();wheel(widget);assert value()==before
        widget.setReadOnly(False);widget.setEnabled(False);wheel(widget);assert value()==before
        widget.setEnabled(True);widget.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        apply_design(root);assert widget.focusPolicy()==Qt.FocusPolicy.NoFocus
    finally:root.close()


@pytest.mark.parametrize('kind',['list','memo'])
def test_lists_and_multiline_bodies_scroll_without_selecting_them(qapp,kind):
    widget=QListWidget() if kind=='list' else QPlainTextEdit()
    if kind=='list':widget.addItems(['합성 항목 '+str(i) for i in range(100)])
    else:widget.setPlainText('\n'.join('합성 긴 본문 '+str(i) for i in range(100)))
    root,other=show(qapp,widget)
    try:
        other.setFocus();qapp.processEvents();wheel(widget);qapp.processEvents()
        assert widget.verticalScrollBar().value()>0
    finally:root.close()


def test_open_combo_popup_can_scroll_its_list(qapp):
    widget,_,_=control('combo');widget.addItems(['합성 선택 '+str(i) for i in range(100)])
    widget.setMaxVisibleItems(5);root,other=show(qapp,widget)
    try:
        # Opening via Alt+Down avoids a native mouse-release selecting an item
        # immediately when a tall popup overlaps the original click position.
        widget.setFocus();QTest.keyClick(widget,Qt.Key.Key_Down,Qt.KeyboardModifier.AltModifier)
        view=widget.view();popup=view.window()
        until=time.monotonic()+2
        while not view.isVisible() and time.monotonic()<until:
            qapp.processEvents();QTest.qWait(10)
        assert view.isVisible() and popup.isVisible()
        before=view.verticalScrollBar().value();wheel(view.viewport());qapp.processEvents()
        assert view.verticalScrollBar().value()>before
    finally:widget.hidePopup();root.close()

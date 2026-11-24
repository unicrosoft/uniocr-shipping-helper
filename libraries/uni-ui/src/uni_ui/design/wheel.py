"""Keep wheel navigation from changing an unfocused value in designed forms."""
from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QAbstractScrollArea, QAbstractSpinBox, QComboBox, QLineEdit


def _value_control(widget):
    if isinstance(widget, (QAbstractSpinBox, QComboBox)):
        return widget
    if isinstance(widget, QLineEdit):
        parent = widget.parentWidget()
        if isinstance(parent, (QAbstractSpinBox, QComboBox)):
            return parent
    return None


def _designed(widget):
    while widget is not None:
        if widget.property('uniDesignRoot'):
            return True
        widget = widget.parentWidget()
    return False


def _explicit_focus_policy(control):
    # WheelFocus lets Qt focus a hovered control before delivering the wheel.
    # Preserve click/Tab focus, as well as any caller's stricter focus policy.
    if control.focusPolicy() == Qt.FocusPolicy.WheelFocus:
        control.setFocusPolicy(Qt.FocusPolicy.StrongFocus)


def _forward(event, target):
    forwarded = QWheelEvent(QPointF(target.mapFromGlobal(event.globalPosition().toPoint())),
                            event.globalPosition(), event.pixelDelta(), event.angleDelta(),
                            event.buttons(), event.modifiers(), event.phase(), event.inverted(),
                            event.source(), event.pointingDevice())
    forwarded.ignore()
    QApplication.sendEvent(target, forwarded)
    return forwarded.isAccepted()


class _FocusWheelFilter(QObject):
    def eventFilter(self, watched, event):
        kind = event.type()
        if kind not in (QEvent.Type.Wheel, QEvent.Type.Polish, QEvent.Type.Show):
            return False
        control = _value_control(watched)
        if control is None or not _designed(control):
            return False
        _explicit_focus_policy(control)
        if kind != QEvent.Type.Wheel:
            return False
        focus = QApplication.focusWidget()
        if focus is control or (focus is not None and control.isAncestorOf(focus)):
            if watched is not control:
                event.setAccepted(_forward(event, control))
                return True
            return False
        if isinstance(control, QComboBox) and control.view().isVisible():
            return False  # An explicitly opened popup keeps its native scrolling.
        # Application filters consume the widget event before Qt's usual parent
        # routing. Explicitly hand it to the enclosing viewport, once per area.
        parent = control.parentWidget()
        while parent is not None:
            if isinstance(parent, QAbstractScrollArea) and _forward(event, parent.viewport()):
                event.accept()
                return True
            parent = parent.parentWidget()
        event.ignore()
        return True


def install_focus_wheel(root):
    """Opt in with apply_design; include controls created later without rescanning."""
    app = QApplication.instance()
    if getattr(app, '_uniFocusWheelFilter', None) is None:
        app._uniFocusWheelFilter = _FocusWheelFilter(app)
        app.installEventFilter(app._uniFocusWheelFilter)
    for control in (root, *root.findChildren(QAbstractSpinBox), *root.findChildren(QComboBox)):
        if isinstance(control, (QAbstractSpinBox, QComboBox)):
            _explicit_focus_policy(control)

"""Shared date editor layout rule, without baseline/pixel translations."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDateEdit,QStyle,QStyleOptionSpinBox

MARKER='/* workdori-date-center-v13 */'
RULE=MARKER+'''
QLineEdit[dateTextEditor="true"],QLineEdit[dateTextEditor="true"]:focus {
    min-height:0px;padding:0;border:none;background:transparent;
}
QDateEdit::drop-down {subcontrol-position:center right;}
'''

def align_dates(root):
    if root is None:return
    controls=([root] if isinstance(root,QDateEdit) else [])+root.findChildren(QDateEdit)
    for date in controls:
        editor=date.lineEdit()
        # The outer control's existing height, padding and horizontal metrics
        # remain owned by its current layout. The inner editor must fit the
        # available text rectangle instead of inheriting a 48px field minimum.
        reset=editor.minimumHeight()!=0
        editor.setProperty('dateTextEditor',True)
        if reset:editor.setMinimumHeight(0)
        editor.setAlignment((editor.alignment() & ~Qt.AlignmentFlag.AlignVertical_Mask)|Qt.AlignmentFlag.AlignVCenter)
        local=date.styleSheet()
        if MARKER not in local:date.setStyleSheet(local+'\n'+RULE)
        else:
            option=QStyleOptionSpinBox();date.initStyleOption(option)
            field=date.style().subControlRect(QStyle.ComplexControl.CC_SpinBox,option,QStyle.SubControl.SC_SpinBoxEditField,date)
            geometry=editor.geometry()
            # Native font metrics can enlarge a focused editor symmetrically.
            # That is valid if it shares the style rectangle's center and fits
            # the outer control; a shifted/overflowing editor is stale.
            same_center=geometry.center().y()==field.center().y()
            fits=geometry.top()>=0 and geometry.bottom()<date.height()
            stale=not same_center or not fits
            # QAbstractSpinBox owns the editor geometry. Re-polish its scoped
            # style if an earlier pass cleared the minimum without relaying out
            # the editor. The target comes from Qt's own style text rectangle.
            if reset or stale:date.setStyleSheet(local)


"""Presentation-only application to existing widgets; connections/values stay owned by screens."""
from PySide6.QtCore import QSize
from PySide6.QtWidgets import QWidget,QPushButton,QLineEdit,QTableWidget
from .assets import icon,NAV,action_icon,tabular
from .theme import COLORS as C
from .tables import GridDelegate

def apply_typography(root,*,calendar_type):
    if root is None:return
    for w in [root,*root.findChildren(QWidget)]:
        if w is not root and not w.isVisibleTo(root):continue
        font=w.font();font.setFamily('Pretendard');font=tabular(font)
        if w.font()!=font:
            blocked=w.blockSignals(True);w.setFont(font);w.blockSignals(blocked)
        if isinstance(w,QTableWidget):
            if not isinstance(w.itemDelegate(),GridDelegate):w.setItemDelegate(GridDelegate(w))
        if isinstance(w,QPushButton) and not isinstance(w,calendar_type):
            caption=w.text()
            if w.property('role')=='navigation':
                name=NAV.get(caption)
                if name:w.setIcon(icon(name,C['blue'] if w.isChecked() else C['helper']));w.setIconSize(QSize(24,24));w.setProperty('v12Icon',name)
                continue
            if w.objectName()=='closeDialog':continue
            name=action_icon(caption)
            if name:
                color='#FFFFFF' if w.property('role')=='primary' else C['danger'] if '삭제' in caption else C['text']
                small=name=='circle-help';w.setIcon(icon(name,color,2.5 if small else 2));w.setIconSize(QSize(18,18) if small else QSize(24,24));w.setProperty('v12Icon',name)
                if small:w.setText('도움말');w.setFixedWidth(120)
                elif caption.startswith(('＋','+','‹')) or caption.endswith('›'):w.setText(caption.strip('＋+‹› '))
        if isinstance(w,QLineEdit) and '검색' in w.placeholderText() and not w.property('v12SearchIcon'):
            w.addAction(icon('search',C['helper'],2.5),QLineEdit.ActionPosition.LeadingPosition);w.setProperty('v12SearchIcon',True)
    root.update()

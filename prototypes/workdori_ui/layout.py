"""Existing 8px grid normalization; no text/font sizes are rounded."""
from PySide6.QtWidgets import QWidget,QGridLayout,QHBoxLayout

def normalize_layout(w):
    layout=w.layout()
    if layout is None:return
    role=w.objectName();m=layout.contentsMargins()
    if role=='surface':layout.setContentsMargins(0,0,0,0);layout.setSpacing(0);return
    if role=='panel' or role=='formGroup':layout.setContentsMargins(24,24,24,24)
    elif role=='sidebar':layout.setContentsMargins(16,32,16,24)
    elif any((m.left(),m.top(),m.right(),m.bottom())):
        # Preserve zero-margin structural wrappers. Content insets use 8px units.
        def snap(v):return 0 if not v else max(8,8*round(v/8))
        layout.setContentsMargins(*(snap(x) for x in (m.left(),m.top(),m.right(),m.bottom())))
    for i in range(layout.count()):
        spacer=layout.itemAt(i).spacerItem()
        if spacer:
            size=spacer.sizeHint();policy=spacer.sizePolicy()
            spacer.changeSize(8*round(size.width()/8),8*round(size.height()/8),policy.horizontalPolicy(),policy.verticalPolicy())
    if isinstance(layout,QGridLayout):
        layout.setHorizontalSpacing(24);layout.setVerticalSpacing(8)
    elif isinstance(layout,QHBoxLayout):
        def pane(child):
            return child is not None and (child.objectName() in ('panel','formGroup') or any(x.objectName() in ('panel','formGroup') for x in child.findChildren(QWidget)))
        panes=sum(pane(layout.itemAt(i).widget()) for i in range(layout.count()))
        layout.setSpacing(24 if panes>=2 else 16)
    else:layout.setSpacing(16)

"""Native Qt date selection with presentation-only light theme overrides."""
from PySide6.QtCore import Qt,QDate,QSize
from PySide6.QtGui import QColor,QFont,QPen,QTextCharFormat,QPalette
from PySide6.QtWidgets import QCalendarWidget,QToolButton,QSpinBox
from .assets import load_fonts,icon,tabular,PREFIX
from .theme import COLORS as C
from .widgets import native_date_edit as base_date_edit
from .dates import align_dates

CALENDAR_STYLE=f'''
QCalendarWidget#uniCalendarLight {{background:{C['surface']};color:{C['text']};border:1px solid {C['control']};border-radius:8px;font-family:Pretendard;font-size:18px;}}
QCalendarWidget#uniCalendarLight QWidget#qt_calendar_navigationbar {{background:{C['selected']};border-bottom:1px solid {C['line']};padding:8px;}}
QCalendarWidget#uniCalendarLight QToolButton {{background:transparent;color:{C['blue']};border:1px solid transparent;border-radius:4px;padding:4px 8px;min-height:36px;min-width:32px;font-family:Pretendard;font-size:22px;font-weight:600;}}
QCalendarWidget#uniCalendarLight QToolButton#qt_calendar_monthbutton {{padding-right:24px;}}
QCalendarWidget#uniCalendarLight QToolButton::menu-indicator {{subcontrol-origin:padding;subcontrol-position:right center;image:url({PREFIX}rendered/chevron-down.svg);width:14px;height:14px;}}
QCalendarWidget#uniCalendarLight QToolButton:hover {{background:{C['surface']};border-color:{C['blue']};}}
QCalendarWidget#uniCalendarLight QToolButton:focus {{border:2px solid {C['blue']};}}
QCalendarWidget#uniCalendarLight QToolButton:disabled {{color:{C['helper']};background:{C['cancelled_bg']};border-color:{C['line']};}}
QCalendarWidget#uniCalendarLight QAbstractItemView {{background:{C['surface']};color:{C['text']};border:none;outline:0;font-family:Pretendard;font-size:18px;selection-background-color:{C['blue']};selection-color:white;}}
QCalendarWidget#uniCalendarLight QAbstractItemView:disabled {{background:{C['auxiliary']};color:{C['helper']};}}
QCalendarWidget#uniCalendarLight QSpinBox {{background:{C['surface']};color:{C['text']};border:2px solid {C['blue']};padding:4px 8px;min-height:36px;font-family:Pretendard;font-size:22px;font-weight:600;}}
QCalendarWidget#uniCalendarLight QMenu {{background:{C['surface']};color:{C['text']};border:1px solid {C['control']};font-family:Pretendard;font-size:18px;}}
QCalendarWidget#uniCalendarLight QMenu::item {{padding:8px 16px;}}
QCalendarWidget#uniCalendarLight QMenu::item:selected {{background:{C['selected']};color:{C['blue']};}}
'''

class CalendarPopup(QCalendarWidget):
    def __init__(self,parent=None,*,today_provider=QDate.currentDate):
        load_fonts();super().__init__(parent)
        self._today_provider=today_provider
        self.setObjectName('uniCalendarLight');self.setStyleSheet(CALENDAR_STYLE)
        palette=self.palette()
        for role,key in ((QPalette.ColorRole.Button,'auxiliary'),(QPalette.ColorRole.ButtonText,'text'),(QPalette.ColorRole.Window,'surface'),(QPalette.ColorRole.Base,'surface'),(QPalette.ColorRole.AlternateBase,'auxiliary'),(QPalette.ColorRole.Highlight,'blue')):
            palette.setColor(role,QColor(C[key]))
        self.setPalette(palette)
        font=QFont('Pretendard');font.setPixelSize(18);self.setFont(tabular(font))
        self.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.setMinimumSize(560,440)
        header=QTextCharFormat();header.setBackground(QColor(C['auxiliary']));header.setForeground(QColor(C['text']));header_font=QFont(font);header_font.setWeight(QFont.Weight.DemiBold);header.setFont(header_font);self.setHeaderTextFormat(header)
        self._style_navigation()
        year=self.findChild(QSpinBox,'qt_calendar_yearedit')
        if year is not None:
            year.lineEdit().setMinimumHeight(0)
            year.setStyleSheet('QSpinBox QLineEdit {min-height:0;padding:0;border:none;background:transparent;selection-background-color:#155EEF;selection-color:#FFFFFF;}')
            year_palette=year.palette();year_palette.setColor(QPalette.ColorRole.Highlight,QColor(C['blue']));year_palette.setColor(QPalette.ColorRole.HighlightedText,QColor('#FFFFFF'))
            year.setPalette(year_palette);year.lineEdit().setPalette(year_palette)
        self.currentPageChanged.connect(self._style_navigation)
        for day in (Qt.DayOfWeek.Saturday,Qt.DayOfWeek.Sunday):
            fmt=self.weekdayTextFormat(day);fmt.setForeground(QColor(C['danger']));self.setWeekdayTextFormat(day,fmt)
    def _style_navigation(self,*_):
        # Only the two verified Qt 6.12 standard navigation controls are styled.
        # Date handling remains in QCalendarWidget; no replacement click handlers.
        for name,glyph,caption in (('qt_calendar_prevmonth','chevron-left','이전 달'),('qt_calendar_nextmonth','chevron-right','다음 달')):
            b=self.findChild(QToolButton,name)
            if b is None:raise RuntimeError('날짜 선택창의 이동 버튼을 찾지 못했습니다.')
            b.setArrowType(Qt.ArrowType.NoArrow);b.setIcon(icon(glyph,C['blue']));b.setIconSize(QSize(24,24));b.setFixedSize(48,48);b.setAccessibleName(caption);b.setToolTip(caption)
    def cell_style(self,date):
        enabled=self.isEnabled() and self.minimumDate()<=date<=self.maximumDate()
        selected=date==self.selectedDate();today=date==self._today_provider()
        current=date.month()==self.monthShown() and date.year()==self.yearShown()
        fg=C['text'] if current else C['helper'];bg=C['surface'];border=None
        if current and date.dayOfWeek() in (6,7):fg=C['danger']
        if today:fg=C['blue'];border=C['blue']
        if selected:fg='#FFFFFF';bg=C['blue'];border=C['blue']
        if not enabled:fg=C['helper'];bg=C['cancelled_bg'] if selected else C['auxiliary'];border=C['control'] if today or selected else None
        return dict(enabled=enabled,selected=selected,today=today,current=current,foreground=fg,background=bg,border=border)
    def paintCell(self,painter,rect,date):
        s=self.cell_style(date);painter.save();painter.setClipRect(rect)
        painter.fillRect(rect,QColor(C['surface'] if self.isEnabled() else C['auxiliary']))
        area=rect.adjusted(2,2,-2,-2);painter.setRenderHint(painter.RenderHint.Antialiasing)
        painter.setBrush(QColor(s['background']));painter.setPen(QPen(QColor(s['border']),2) if s['border'] else Qt.PenStyle.NoPen);painter.drawRoundedRect(area,4,4)
        if s['today'] and s['selected']:
            painter.setBrush(Qt.BrushStyle.NoBrush);painter.setPen(QPen(QColor('#FFFFFF' if s['enabled'] else C['helper']),2));painter.drawRoundedRect(area.adjusted(4,4,-4,-4),4,4)
        f=QFont(self.font());f.setPixelSize(18);f.setWeight(QFont.Weight.DemiBold if s['today'] or s['selected'] else QFont.Weight.Normal);painter.setFont(tabular(f));painter.setPen(QColor(s['foreground']));painter.drawText(rect,Qt.AlignmentFlag.AlignCenter,str(date.day()))
        painter.restore()

def install_calendar(editor,*,today_provider=QDate.currentDate):
    """Attach presentation only; the caller keeps the date, format and range."""
    if not editor.calendarPopup():raise ValueError('Enable the caller-owned calendar popup before attachment')
    current=editor.calendarWidget()
    if isinstance(current,CalendarPopup):return current
    popup=CalendarPopup(today_provider=today_provider)
    editor.setCalendarWidget(popup);align_dates(editor)
    return popup

def date_edit(value):
    editor=base_date_edit(value);install_calendar(editor);return editor

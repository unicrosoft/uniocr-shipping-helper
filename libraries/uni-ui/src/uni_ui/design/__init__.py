"""Approved high-visibility LIGHT design. Explicitly opt in per container."""
DESIGN_VERSION='1.4'
from .theme import COLORS,GRID
from .assets import load_fonts,design_font,icon
from .widgets import label,button,module_button,line_edit,multiline_edit,row,column,panel,fields,scroll,table
from .tables import RowDelegate,STATUS_ROLE
from .calendar import CalendarPopup,date_edit,install_calendar
from .dialogs import Prompt
from .presentation import apply_design

"""Provenance and readability checks for bundled design assets only."""
import hashlib
import pytest
from PySide6.QtCore import QDate,Qt
from PySide6.QtGui import QFontMetricsF,QPalette

def test_original_asset_hashes_and_redeployment_notices(qapp):
    from uni_ui.design.assets import asset_manifest,read_resource,HERE
    data=asset_manifest();count=0
    for name,info in data['files'].items():
        if name.startswith(('fonts/','lucide/','rendered/')):
            raw=read_resource(name);assert hashlib.sha256(raw).hexdigest()==info['sha256'];count+=1
    # The approved upstream manifest contains 3 fonts and 30 icons.
    assert count==33
    for name in ('Pretendard-OFL-1.1.txt','Lucide-ISC-and-Feather-MIT.txt'):
        assert (HERE/'resources/licenses'/name).read_text(encoding='utf-8').strip()
    bundle=__import__('json').loads((HERE/'resources/bundle-manifest.json').read_text(encoding='utf-8'))
    raw=(HERE/'resources/design-system.rcc').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==bundle['files']['design-system.rcc']['sha256']

def test_tabular_numerals_and_exact_design_tokens(qapp):
    from uni_ui.design import design_font,COLORS,GRID
    metrics=QFontMetricsF(design_font());widths=[metrics.horizontalAdvance(str(n)) for n in range(10)]
    assert max(widths)-min(widths)<.01
    assert GRID['control']==48 and GRID['basic']==8 and GRID['small']==4
    assert COLORS['selected']=='#E8F0FF' and COLORS['blue']=='#155EEF'
    with pytest.raises(TypeError):COLORS['blue']='#000000'

def contrast(fg,bg):
    def luminance(value):
        channels=[int(value[i:i+2],16)/255 for i in (1,3,5)]
        return sum(v*k for v,k in zip([x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in channels],(.2126,.7152,.0722)))
    a,b=sorted([luminance(fg),luminance(bg)]);return (b+.05)/(a+.05)

@pytest.mark.parametrize('fg,bg',[('text','surface'),('helper','canvas'),('helper','cancelled_bg'),
    ('success','success_bg'),('info','info_bg'),('warning','warning_bg'),('danger','danger_bg'),
    ('waiting','waiting_bg'),('cancelled','cancelled_bg'),('blue','selected')])
def test_text_contrast_for_each_defined_state(fg,bg):
    from uni_ui.design import COLORS
    assert contrast(COLORS[fg],COLORS[bg])>=4.5

def test_today_and_selected_are_independent_and_native_year_is_not_clipped(qapp):
    from uni_ui.design import date_edit,apply_design
    from PySide6.QtWidgets import QToolButton,QSpinBox
    p=date_edit(QDate(2026,11,30));apply_design(p);c=p.calendarWidget();c._today_provider=lambda:QDate(2026,11,20)
    a=c.cell_style(QDate(2026,11,20));b=c.cell_style(QDate(2026,11,30));assert a['today'] and not a['selected'] and b['selected'] and not b['today']
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    p.show();QTest.mouseClick(p,Qt.MouseButton.LeftButton,pos=QPoint(p.width()-16,p.height()//2))
    for _ in range(5):qapp.processEvents()
    assert c.isVisible()
    c.findChild(QToolButton,'qt_calendar_yearbutton').click()
    for _ in range(5):qapp.processEvents()
    year=c.findChild(QSpinBox,'qt_calendar_yearedit');e=year.lineEdit()
    assert year.isVisible() and e.minimumHeight()==0 and e.geometry().top()>=0 and e.geometry().bottom()<year.height()
    assert e.palette().color(QPalette.ColorRole.Highlight).name()=='#155eef'
    c.close();p.close()

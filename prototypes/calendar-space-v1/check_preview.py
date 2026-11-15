"""UI preview interactions only. Never a product persistence certification."""
from argparse import ArgumentParser
from dataclasses import asdict
import json
from pathlib import Path
from preview import SpacePreview, install_preview_fonts, ROOT
from PySide6.QtCore import Qt, QPoint, QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from work_calendar.layout_verification import stable_assessment

parser=ArgumentParser(); parser.add_argument('--output',type=Path,required=True); args=parser.parse_args()
out=args.output.resolve()
if not out.is_relative_to(ROOT/'.local/calendar-space-v1') or out.exists(): raise ValueError('Use a new prototype-only report.')
app=QApplication([]); install_preview_fonts(app)
checks=[]


def check(value,name):
    checks.append(dict(name=name,passed=bool(value)))
    if not value: raise AssertionError(name)


for theme in ('dark','light'):
    page=SpacePreview(theme=theme); original=[asdict(r) for r in page.store.rows]
    page.resize(640,480); page.show(); stable_assessment(page)
    for width,height in ((1500,950),(1500,480),(640,480),(1500,950),(1500,480)):
        page.resize(width,height); app.processEvents(); QTest.qWait(60); page.seed_ratios()
        assessment=stable_assessment(page)
        check(not any(f['status']=='fail' for f in assessment['findings']),f'{theme} resize {width}x{height}')
        check(page.compressed==(height<620),f'{theme} compact header follows height {height}')
        check(all(page.rect().contains(QRect(w.mapTo(page,QPoint()),w.size()))
                  for w in (page.date,page.today,page.mode,page.new_button,page.previous,page.next)),f'{theme} controls inside {width}')
    page.month_list.scrollToTop(); app.processEvents()
    item=page.month_list.item(1); rect=page.month_list.visualItemRect(item)
    QTest.mouseClick(page.month_list.viewport(),Qt.MouseButton.LeftButton,pos=QPoint(rect.x()+70,rect.center().y()))
    check(page.selected.key==item.data(Qt.ItemDataRole.UserRole).key,f'{theme} title selects')
    check(original==[asdict(r) for r in page.store.rows],f'{theme} selection does not complete')
    page.month_list.setCurrentRow(0); app.processEvents()
    a=page.month_list.verticalScrollBar(); b=page.month_detail.document.verticalScrollBar()
    before=b.value(); a.setValue(a.maximum()); app.processEvents()
    check(b.value()==before,f'{theme} list scroll independent')
    before=a.value(); b.setValue(b.maximum()); app.processEvents()
    check(a.value()==before,f'{theme} document scroll independent')
    for mode in (1,2,0):
        page.mode.setCurrentIndex(mode); app.processEvents(); QTest.qWait(40)
        check(page.views.currentIndex()==mode,f'{theme} existing view {mode}')
    page.month_side.setSizes([400,600]); app.processEvents()
    ratio=page.month_side.sizes()[0]/sum(page.month_side.sizes())
    page.resize(1500,950); app.processEvents(); QTest.qWait(70)
    check(abs(page.month_side.sizes()[0]/sum(page.month_side.sizes())-ratio)<.03,
          f'{theme} existing user splitter position retained when height increases')
    check(original==[asdict(r) for r in page.store.rows],f'{theme} synthetic values preserved')
    page.hide(); page.deleteLater(); app.processEvents()
out.parent.mkdir(parents=True,exist_ok=True)
out.write_text(json.dumps(dict(prototype_only=True,database_opened=False,checks=checks),ensure_ascii=False,indent=2),encoding='utf-8')
print(f'{len(checks)} preview checks passed; no persistence or product EXE verification claimed.')

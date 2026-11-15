"""Additional current editor captures for review, not product tests."""
from pathlib import Path
from argparse import ArgumentParser
from preview import *
from PySide6.QtTest import QTest
p=ArgumentParser();p.add_argument('--output',type=Path,required=True);a=p.parse_args();out=a.output.resolve();assert out.is_relative_to(ROOT/'.local/calendar-color-v1') and out.is_dir()
app=QApplication([]);app.setQuitOnLastWindowClosed(False);fonts(app)
def settle():
 for _ in range(3):app.processEvents();QTest.qWait(12)
for theme in ('dark','light'):
 page=ColorPage(SyntheticStore(),theme=theme);page.resize(1920,1080);page.show();settle()
 for kind in ('new','edit','edit-completed','small'):
  item=None if kind=='new' else next(r for r in page.rows if r.date=='2026-11-15' and r.done==(kind=='edit-completed'))
  e=EventEditor(page.store,'2026-11-15',page,item=item);e.resize(*( (440,380) if kind=='small' else (650,750) ));e.show();settle()
  if kind=='new':e.title.setText('합성 · 새 일정 색상 미리보기')
  assert e.grab().save(str(out/f'{theme}-editor-{kind}-before.png'));e.hide();e.deleteLater();settle()
 page.hide();page.deleteLater();settle()
print('Captured original 0.2.27 editor widgets for both themes; no DB or save calls.')

"""Capture synthetic before/after geometry; not an EXE or persistence test."""
from argparse import ArgumentParser
import hashlib
import json
import os
from pathlib import Path

parser = ArgumentParser()
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
from preview import SpacePreview, SyntheticRows, CalendarPage, THEMES, install_preview_fonts, ROOT
from PySide6.QtCore import QDate, Qt, QRect, QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from work_calendar.layout_verification import stable_assessment, summary

out = args.output.resolve()
if not out.is_relative_to(ROOT / '.local/calendar-space-v1'):
    raise ValueError('Use a new prototype-only capture directory.')
out.mkdir(parents=True, exist_ok=False)
paths = [ROOT/'src/uni_ocr/work_calendar'/f'{name}.py' for name in ('page','views','detail','editor','store','rules','layout_verification')]
before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
app = QApplication([]); app.setQuitOnLastWindowClosed(False); install_preview_fonts(app)
report = dict(prototype_only=True, database_opened=False, settings_used=False, platform=app.platformName(),
              scale=os.environ.get('QT_SCALE_FACTOR','1'), samples=[], errors=[],
              physical_screen_certified=False, persistence_verified=False)
cases = [('wide',1500,950,30), ('short',1500,480,30), ('compact',640,480,30),
         ('minimum',1500,300,30), ('empty',1500,480,0), ('single',1500,480,1)]
for theme in ('dark','light'):
    for label,width,height,count in cases:
        for version in ('before','after'):
            store = SyntheticRows(count)
            page = SpacePreview(theme=theme,count=count) if version=='after' else CalendarPage(store)
            if version=='before':
                page.apply_workspace_theme(THEMES[theme]); page.date.setDate(QDate(2026,11,15))
            page.resize(width,height); page.show()
            for _ in range(5): app.processEvents(); QTest.qWait(15)
            page.seed_ratios()
            if page.month_list.count(): page.month_list.setCurrentRow(0); page.month_list.scrollToTop()
            stable_assessment(page)
            # Capture the same explicit top-of-document position in both variants.
            page.month_detail.document.verticalScrollBar().setValue(0)
            app.processEvents(); QTest.qWait(25)
            sample = stable_assessment(page)
            sample.update(theme=theme,case=label,version=version,count=count,requested_size=[width,height])
            if version=='after':
                sample['prototype_checks'] = {
                    'same_literal_title_and_body': not count or (
                        page.selected.event.title in page.month_detail.document.toPlainText()
                        and page.selected.event.details in page.month_detail.document.toPlainText()),
                    'row_height_unchanged': page.month_list.itemDelegate().HEIGHT==46,
                    'detail_actions_remain_enabled': not count or (page.edit_button.isEnabled() and page.delete_button.isEnabled()),
                    'date_controls_visible': all(w.isVisibleTo(page) for w in (page.date,page.today,page.previous,page.next,page.mode,page.new_button)),
                    'date_controls_inside_page': all(page.rect().contains(QRect(w.mapTo(page,QPoint()),w.size()))
                        for w in (page.date,page.today,page.previous,page.next,page.mode,page.new_button)),
                    'no_changed_source': all(hashlib.sha256(p.read_bytes()).hexdigest()==before[str(p)] for p in paths),
                }
                if not all(sample['prototype_checks'].values()): report['errors'].append([theme,label,'prototype check'])
            name=f'{theme}-{label}-{version}.png'
            if not page.grab().save(str(out/name)): report['errors'].append([theme,label,'capture'])
            sample['capture']=name; report['samples'].append(sample)
            page.hide(); page.deleteLater(); app.processEvents()
report['product_source_unchanged']=all(hashlib.sha256(p.read_bytes()).hexdigest()==before[str(p)] for p in paths)
report.update(summary(report['samples']))
(out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
for sample in report['samples']:
    ratio=sample['findings'][1]
    print(sample['theme'],sample['case'],sample['version'],sample['metrics']['page_size'],
          sample['metrics']['split_sizes'],ratio['status'],sample['metrics']['complete_visible_rows'])
print('Prototype-only checks:',report['errors'])
raise SystemExit(1 if report['errors'] or report['failures'] or not report['product_source_unchanged'] else 0)

"""Inspect unchanged calendar widgets with explicitly isolated synthetic stores."""
from argparse import ArgumentParser
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sys


def main():
    parser = ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--surface', choices=('controlled', 'native'), required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    project = Path(__file__).resolve().parents[1]
    for key, part in (('LOCALAPPDATA', 'profile/local'), ('APPDATA', 'profile/roaming'),
                      ('TEMP', 'temp'), ('TMP', 'temp')):
        folder = root / part
        folder.mkdir(parents=True, exist_ok=True)
        os.environ[key] = str(folder)

    def audit(event, values):
        if event == 'sqlite3.connect' and str(values[0]) != ':memory:':
            value = str(values[0])
            if value.startswith('file:'):
                from urllib.parse import unquote, urlsplit
                value = unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):
                raise PermissionError('Calendar layout QA refused a database outside its new test root.')
    sys.addaudithook(audit)
    sys.path.insert(0, str(project / 'src/uni_ocr'))
    import _uni_ui_library
    from PySide6.QtCore import QPoint, QDate, QTimer, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication, QMessageBox, QWidget
    from uni_ui.workspace import THEMES
    from work_calendar.editor import EventEditor
    from work_calendar.page import CalendarPage
    from work_calendar.rules import Event
    from work_calendar.store import CalendarStore
    from work_calendar.layout_verification import finding, stable_assessment, summary

    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    platform = app.platformName()
    if (args.surface == 'controlled') != (platform == 'offscreen'):
        raise ValueError('Requested surface and actual Qt platform differ.')
    ui_paths = ['src/uni_ocr/work_calendar/' + name + '.py'
                for name in ('page', 'views', 'detail', 'editor', 'store', 'rules', 'density')]
    fingerprints = {p: hashlib.sha256((project / p).read_bytes()).hexdigest() for p in ui_paths}
    samples = []

    def checked(sample, name, ok, reason):
        sample['findings'].append(finding(name, 'pass' if ok else 'fail', reason))

    def snapshot(store):
        return hashlib.sha256(store.connection.serialize()).hexdigest()

    def interactions(page, sample):
        listing = page.month_list
        if not listing.count():
            checked(sample, 'empty actions remain disabled',
                    not page.edit_button.isEnabled() and not page.delete_button.isEnabled(),
                    'An empty date must not enable edit/delete.')
            return
        listing.scrollToTop()
        app.processEvents()
        row = next((listing.item(i) for i in range(listing.count())
                    if listing.viewport().rect().contains(listing.visualItemRect(listing.item(i)))), None)
        if row is None:
            sample['findings'].append(finding('native row selection',
                'not_run' if sample['metrics'].get('list_has_insufficient_space') else 'fail',
                'No complete row fits for the click test; never record this operation as passed.'))
        else:
            rect = listing.visualItemRect(row)
            QTest.mouseClick(listing.viewport(), Qt.MouseButton.LeftButton,
                             pos=QPoint(rect.x() + 70, rect.center().y()))
            app.processEvents()
            checked(sample, 'native row selection', page.selected is not None,
                    'Title click selects an occurrence without checking completion.')
        list_bar = listing.verticalScrollBar()
        doc_bar = page.month_detail.document.verticalScrollBar()
        original = list_bar.value(), doc_bar.value()
        if list_bar.maximum():
            before = doc_bar.value()
            list_bar.setValue(list_bar.maximum())
            app.processEvents()
            checked(sample, 'list scroll independent of detail', doc_bar.value() == before,
                    'Scrolling the list does not scroll the selected document.')
        else:
            sample['findings'].append(finding('list scroll independent of detail', 'not_applicable',
                                              'All rows fit; no list scrolling is required.'))
        if doc_bar.maximum():
            before = list_bar.value()
            doc_bar.setValue(doc_bar.maximum())
            app.processEvents()
            checked(sample, 'detail scroll independent of list', list_bar.value() == before,
                    'Scrolling the full literal document does not scroll the list.')
        else:
            sample['findings'].append(finding('detail scroll independent of list', 'not_applicable',
                                              'Document fits; no document scrolling is required.'))
        list_bar.setValue(original[0]); doc_bar.setValue(original[1])
        reached = set()
        page.activateWindow()
        app.processEvents()
        listing.setFocus()
        app.processEvents()
        focus_trace = []
        for _ in range(len(page.findChildren(QWidget)) + 2):
            focus = app.focusWidget()
            if len(focus_trace) < 12:
                focus_trace.append(None if focus is None else dict(widget=type(focus).__name__,
                    text=focus.text() if hasattr(focus,'text') else focus.objectName()))
            for name, control in (('edit', page.edit_button), ('delete', page.delete_button)):
                if focus is control:
                    reached.add(name)
            if len(reached) == 2:
                break
            QTest.keyClick(focus if focus is not None else page, Qt.Key.Key_Tab)
            app.processEvents()
        sample['keyboard_focus_trace'] = focus_trace
        checked(sample, 'keyboard edit delete access', reached == {'edit', 'delete'},
                'Tab navigation must reach both enabled actions.')
        for operation, expected in (('edit', EventEditor), ('delete', QMessageBox)):
            observed = []
            def dismiss():
                dialog = QApplication.activeModalWidget()
                observed.append(isinstance(dialog, expected))
                if dialog is not None:
                    dialog.reject()
            QTimer.singleShot(20, dismiss)
            QTest.mouseClick(page.edit_button if operation == 'edit' else page.delete_button,
                             Qt.MouseButton.LeftButton)
            app.processEvents()
            checked(sample, operation + ' opens existing dialog and cancels', observed == [True],
                    'Open through the existing action and cancel without modifying data.')

    sizes = [('wide', (1500, 950)), ('compact', (640, 480)),
             ('boundary-1099', (1099, 700)), ('boundary-1100', (1100, 700)),
             ('limited-height', (1500, 480)), ('minimum-height', (1500, 300))]
    available = app.primaryScreen().availableGeometry()
    completed = False
    fatal_errors = []
    try:
        for number in (0, 1, 30):
            store = CalendarStore(root / ('synthetic-' + str(number) + '.sqlite3'))
            for i in range(number):
                store.add(Event(('합성 긴 제목 · 원문 ' * 14) if i == 0 else '합성 일정 ' + str(i),
                                '2026-11-15', '합성 원문 <b>문자 그대로</b>\n' * 80, kind='daily'))
            for occurrence in store.occurrences('2026-11-15', '2026-11-15')[::3]:
                store.set_done(occurrence, True)
            page = CalendarPage(store)
            page.date.setDate(QDate(2026, 11, 15))
            page.mode.setCurrentIndex(0)
            initial = snapshot(store)
            try:
                for theme in ('dark', 'light'):
                    page.apply_workspace_theme(THEMES[theme])
                    for label, requested in sizes:
                        sample = dict(theme=theme, dataset_count=number, case=label,
                                      surface=args.surface, requested_size=list(requested), findings=[],
                                      undersized_diagnostic=label=='minimum-height')
                        samples.append(sample)
                        # Never enlarge a native window beyond the real available logical screen.
                        if args.surface == 'native' and (requested[0] > available.width() or requested[1] > available.height()):
                            sample['findings'].append(finding('native requested window', 'not_run',
                                'Requested logical size does not fit this physical screen at this DPR.'))
                            continue
                        try:
                            page.resize(*requested); page.show(); app.processEvents()
                            page.seed_ratios()
                            stable_assessment(page)
                            if page.month_list.count():
                                page.month_list.setCurrentRow(0)
                                page.month_list.scrollToTop()
                            sample.update(stable_assessment(page))
                            if args.surface == 'native':
                                frame = page.frameGeometry()
                                # CalendarPage.move() navigates dates; use QWidget's geometry API explicitly.
                                QWidget.move(page, available.x() + max(0, (available.width() - frame.width()) // 2),
                                             available.y() + max(0, (available.height() - frame.height()) // 2))
                                app.processEvents()
                                fits = available.contains(page.frameGeometry())
                                sample['findings'].append(finding('native window fits available screen',
                                    'pass' if fits else 'space_constraint',
                                    'Actual frame, including system borders, must fit the current screen.'))
                            if not any(f['status'] in ('fail', 'not_run') for f in sample['findings']):
                                interactions(page, sample)
                            checked(sample, 'store and completion history unchanged', snapshot(store) == initial,
                                    'Resize/theme/selection/dialog cancellation must not write calendar records.')
                            if number in (0, 30):
                                filename = f'{theme}-{number}-{label}.png'
                                checked(sample, 'capture', page.grab().save(str(root / filename)), 'Synthetic calendar only.')
                                sample['capture'] = filename
                        except Exception as exc:
                            sample['findings'].append(finding('case completed', 'fail', type(exc).__name__ + ': ' + str(exc)))
            finally:
                if page.editor is not None:
                    page.editor.done(0)
                page.hide(); page.deleteLater(); app.processEvents(); store.close()
        completed = True
    except Exception as exc:
        fatal_errors.append(type(exc).__name__ + ': ' + str(exc))
    finally:
        unchanged = all(hashlib.sha256((project / p).read_bytes()).hexdigest() == sha for p, sha in fingerprints.items())
        totals = summary(samples)
        requested_scale = float(os.environ.get('QT_SCALE_FACTOR', '1'))
        actual_scale = app.primaryScreen().devicePixelRatio()
        scale_matches = actual_scale == requested_scale and all(
            s['metrics']['dpr'] == requested_scale for s in samples if s.get('metrics'))
        totals['all_applicable_passed'] = bool(totals['all_applicable_passed'] and completed
            and not fatal_errors and unchanged and scale_matches)
        report = dict(created_at=datetime.now().astimezone().isoformat(timespec='seconds'),
                      surface=args.surface, qt_platform=platform, qt_scale=os.environ.get('QT_SCALE_FACTOR', '1'),
                      actual_qt_scale=actual_scale, requested_scale_applied=scale_matches,
                      matrix_completed=completed, fatal_errors=fatal_errors,
                      available_logical_screen=[available.x(), available.y(), available.width(), available.height()],
                      samples=samples, **totals, product_ui_unchanged=unchanged,
                      business_database_used=False, personal_settings_used=False,
                      controlled_render_is_physical_display_test=False,
                      passed_executed_checks=completed and not fatal_errors and unchanged and scale_matches
                      and totals['failures'] == 0 and totals['status_counts']['pass'] > 0)
        (root / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({k: report[k] for k in ('surface', 'qt_platform', 'qt_scale', 'status_counts',
                          'all_applicable_passed', 'product_ui_unchanged', 'passed_executed_checks')}, ensure_ascii=True), flush=True)
    return 0 if report['passed_executed_checks'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

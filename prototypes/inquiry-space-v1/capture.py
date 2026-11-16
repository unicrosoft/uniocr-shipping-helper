"""Qt rendering checks of the proposal only; does not run any product module."""
import argparse, json, os
from pathlib import Path
from PySide6.QtCore import QPoint, QRect, QTimer
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from preview import Preview, AUDIT, install_fonts

parser = argparse.ArgumentParser(); parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args(); args.output.mkdir(parents=True, exist_ok=False)
app = QApplication([]); app.setQuitOnLastWindowClosed(False)
install_fonts(app)
checks, captures, constraints = [], [], []
def settle(): app.processEvents(); QTest.qWait(60); app.processEvents()
def check(ok, text):
    checks.append(dict(passed=bool(ok), name=text))
    if not ok: raise AssertionError(text)
def inside(parent, child): return parent.rect().contains(QRect(child.mapTo(parent, QPoint()), child.size()))
scale = int(os.environ.get('QT_SCALE_FACTOR', '1'))
sizes = [('wide', 1880, 990), ('small', 960, 510)] if scale == 1 else [('desktop', 940, 495), ('small', 700, 460)]
for theme in ('light', 'dark'):
    for name, width, height in sizes:
        w = Preview(theme); w.resize(width, height); w.show(); settle()
        w.splitter.setSizes([width*4//10, width*6//10]); settle()
        viewport = w.detail_scroll.viewport().height()
        if name == 'small' and viewport < 190:
            constraints.append(dict(theme=theme, size=name, target_detail_height=190,
                                    actual_detail_height=viewport, status='space_constrained', target_met=False))
        else:
            check(viewport >= 190, f'{theme}/{name}: detail viewport >=190 logical px ({viewport})')
        check(inside(w, w.review), f'{theme}/{name}: review entry fully inside window')
        check(inside(w, w.filter_button), f'{theme}/{name}: filter entry fully inside window')
        check(w.width() == width and w.height() == height, f'{theme}/{name}: no forced enlargement')
        filename = f'{theme}-{name}-default.png'; check(w.grab().save(str(args.output/filename)), 'capture '+filename)
        captures.append(dict(file=filename, theme=theme, size=name, logical_size=[w.width(), w.height()],
                             dpr=w.devicePixelRatioF(), detail_viewport_height=viewport))
        w.memo.setPlainText('합성 미저장 메모 · 원문과 별도'); settle()
        memo_id, value, selected = id(w.memo), w.memo.toPlainText(), w.records.currentRow()
        w.toggle_filters(); settle()
        check(w.detail_scroll.viewport().height() == viewport, f'{theme}/{name}: filter dialog does not shrink detail')
        w.filters['회사'].setCurrentIndex(1); w.proof.setChecked(True); settle()
        w.filters['기간'].setCurrentText('사용자 지정'); w.filters['배차 수단'].setCurrentText('고쏙'); settle()
        check(w.detail_scroll.viewport().height() == viewport, f'{theme}/{name}: long condition summary remains one row')
        check(inside(w.filter_dialog, w.filter_close), f'{theme}/{name}: filter close button inside dialog')
        check(w.filter_dialog.width() <= width and w.filter_dialog.height() <= height, f'{theme}/{name}: filter dialog fits')
        filename = f'{theme}-{name}-filters.png'; check(w.filter_dialog.grab().save(str(args.output/filename)), 'capture '+filename)
        w.filter_close.click(); settle()
        check(w.filters['회사'].currentIndex() == 1 and w.proof.isChecked(), f'{theme}/{name}: close preserves condition values')
        w.show_section(True); w.show_section(False); w.toggle_theme(); w.toggle_theme(); settle()
        check(w.memo.toPlainText() == value and id(w.memo) == memo_id and w.dirty, f'{theme}/{name}: views/theme preserve dirty editor')
        timer = QTimer(w); timer.setInterval(10)
        def keep_editing():
            box = QApplication.activeModalWidget()
            if isinstance(box, QMessageBox):
                next(b for b in box.buttons() if b.text() == '계속 편집').click()
        timer.timeout.connect(keep_editing); timer.start(); w.records.setCurrentRow(1); timer.stop(); settle()
        check(w.records.currentRow() == selected and w.memo.toPlainText() == value, f'{theme}/{name}: cancel selection preserves memo')
        timer.start(); w.close(); timer.stop(); settle()
        check(w.isVisible() and w.dirty, f'{theme}/{name}: cancel close keeps input')
        w.editor.show(); settle(); timer.start(); w.editor.close(); timer.stop(); settle()
        check(w.editor.isVisible() and w.memo.toPlainText() == value, f'{theme}/{name}: modal editor cancel retains unsaved memo')
        w.editor.force_close = True; w.editor.close()
        w.closed_for_test = True; w.close(); w.deleteLater(); settle()
alternatives = []
for theme in ('light', 'dark'):
    name, width, height = sizes[0]
    w = Preview(theme, 'inline'); w.resize(width, height); w.show(); settle()
    before = w.detail_scroll.viewport().height(); w.memo.setPlainText('합성 미저장 메모'); memo_id = id(w.memo)
    w.toggle_filters(); settle(); after = w.detail_scroll.viewport().height()
    check(after < before, f'{theme}/inline: visible conditions consume detail height (tradeoff)')
    check(inside(w, w.review), f'{theme}/inline: review entry remains inside')
    check(w.width() == width and w.height() == height, f'{theme}/inline: scrollable conditions prevent forced enlargement')
    filename = f'{theme}-{name}-inline-open.png'; check(w.grab().save(str(args.output/filename)), 'capture '+filename)
    w.toggle_filters(); settle()
    check(id(w.memo) == memo_id and w.memo.toPlainText() == '합성 미저장 메모' and w.dirty, f'{theme}/inline: collapse preserves editor')
    alternatives.append(dict(theme=theme, file=filename, before=before, after=after))
    w.closed_for_test = True; w.close(); w.deleteLater(); settle()
result = dict(prototype_only=True, product_persistence_verified=False, scale=scale, audit=AUDIT, alternatives=alternatives,
              checks=checks, constraints=constraints, captures=captures)
(args.output/'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(dict(scale=scale, checks=len(checks), constraints=len(constraints), captures=len(captures), audit=AUDIT)))

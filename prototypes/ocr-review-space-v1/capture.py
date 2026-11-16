"""Inspectable Qt captures and in-memory interaction checks; no product imports."""
from pathlib import Path
import argparse,json
from preview import Preview,AUDIT,install_fonts
from PySide6.QtCore import Qt,QTimer,QPoint,QRect
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox

parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
app=QApplication([]);install_fonts(app);app.setQuitOnLastWindowClosed(False)
checks=[];captures=[]
def check(ok,label):
    checks.append(dict(name=label,passed=bool(ok)))
    if not ok:raise AssertionError(label)
def settle():
    app.processEvents();QTest.qWait(70);app.processEvents()
scale=float(__import__('os').environ.get('QT_SCALE_FACTOR','1'))
sizes=[('wide',1240,820),('small',640,480)] if scale==1 else [('compact',936,468)]
for theme in ('dark','light'):
    for size,width,height in sizes:
        w=Preview(theme);w.resize(width,height);w.show();settle();w.splitter.setSizes([width*55//100,width*45//100]);w.section.setCurrentIndex(1);settle()
        if __import__('os').environ.get('QT_QPA_PLATFORM')!='offscreen':
            area=w.screen().availableGeometry();frame=w.frameGeometry()
            w.move(area.x()+max(0,(area.width()-frame.width())//2),area.y()+max(0,(area.height()-frame.height())//2));settle()
            check(area.contains(w.frameGeometry()),f'{theme}/{size} native window fits desktop')
        w.view.focus_quantity();settle()
        height_actual=w.view.viewport().height()
        check(height_actual>=200,f'{theme}/{size} source viewport >=200 logical px: {height_actual}')
        for control in (w.save,w.cancel,w.focus_button,w.fit_mode):
            check(w.rect().contains(QRect(control.mapTo(w,QPoint()),control.size())),f'{theme}/{size} action fully inside: {control.text() if hasattr(control,"text") else "fit mode"}')
        name=f'{theme}-{size}-balanced.png';check(w.grab().save(str(out/name)),'capture '+name)
        captures.append(dict(file=name,theme=theme,mode='balanced',size=size,width=w.width(),height=w.height(),dpr=w.devicePixelRatioF(),source_height=height_actual))
        # Move between existing panels/tools without replacing edit widgets or source view.
        w.section.setCurrentIndex(3);w.memo.setFocus();QTest.keyClicks(w.memo,'Synthetic unsaved memo');settle()
        before=w.memo.toPlainText();edit_id=id(w.memo);transform=w.view.transform();scroll=w.view.verticalScrollBar().value()
        w.show_tools();settle();check(w.memo.toPlainText()==before and id(w.memo)==edit_id and w.dirty,'tools preserve unsaved memo')
        check(w.view.transform()==transform and w.view.verticalScrollBar().value()==scroll,'tools preserve original zoom and position')
        if scale==2 and theme=='dark':w.grab().save(str(out/'dark-compact-tools.png'))
        w.hide_tools();w.section.setCurrentIndex(1);settle();w.toggle_source();settle();w.view.focus_quantity();settle()
        check(w.memo.toPlainText()==before and w.dirty and id(w.memo)==edit_id,'source focus preserves edit state')
        name=f'{theme}-{size}-focus.png';check(w.grab().save(str(out/name)),'capture '+name)
        captures.append(dict(file=name,theme=theme,mode='focus',size=size,width=w.width(),height=w.height(),dpr=w.devicePixelRatioF(),source_height=w.view.viewport().height()))
        w.toggle_source();settle();check(w.memo.toPlainText()==before and w.dirty,'return preserves edit state')
        w.toggle_source();settle();w.show_tools();settle()
        check(w.right.isVisible() and not w.source_only and w.memo.toPlainText()==before and w.dirty,'source focus tools reveal comparison without losing edits')
        w.hide_tools();settle()
        w.table.setCurrentCell(0,0);values=[w.table.item(0,c).text() for c in range(5)];w.remove_item();w.restore_item()
        check([w.table.item(0,c).text() for c in range(5)]==values,'remove/undo retains five item columns in memory')
        if scale==2 and theme=='dark':
            timer=QTimer(w);timer.setInterval(10)
            def answer():
                dialog=QApplication.activeModalWidget()
                if isinstance(dialog,QMessageBox):
                    next(b for b in dialog.buttons() if b.text()=='계속 편집').click()
            timer.timeout.connect(answer);timer.start();w.reject();timer.stop()
            check(w.isVisible() and w.dirty and w.memo.toPlainText()==before,'Cancel close retains unsaved memo')
        w.dirty=False;w.done(0);w.deleteLater();settle()
result=dict(prototype_only=True,product_persistence_verified=False,audit=AUDIT,scale=scale,captures=captures,checks=checks)
(out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(scale=scale,checks=len(checks),captures=len(captures),audit=AUDIT),ensure_ascii=True))

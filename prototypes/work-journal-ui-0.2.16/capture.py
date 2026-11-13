"""Capture native Windows Qt mockups, not production windows or user files."""
import argparse
import json
import os
from pathlib import Path
import sys

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--scale',choices=('1','2'),required=True)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
os.environ['QT_SCALE_FACTOR']=args.scale
from PySide6.QtCore import Qt, QPoint, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from preview import Preview, DAY

root=Path(__file__).resolve().parent
output=args.output.resolve()
if not output.is_relative_to(root/'captures') or output.exists():
    raise ValueError('Use a new directory within this prototype captures folder.')
output.mkdir(parents=True)
app=QApplication(sys.argv);app.setStyle('Fusion');app.setQuitOnLastWindowClosed(False)
report={'passed':False,'synthetic_only':True,'product_connected':False,'database_access':False,
        'qt_scale':args.scale,'platform':app.platformName(),'checks':[],'screens':[]}


def check(value,name):
    report['checks'].append({'name':name,'passed':bool(value)})
    if not value:raise AssertionError(name)


def settle():
    for _ in range(3):app.processEvents();QTest.qWait(25)


def contained(window,widget):
    point=widget.mapTo(window,QPoint(0,0))
    return widget.isVisible() and point.x()>=0 and point.y()>=0 and point.x()+widget.width()<=window.width() and point.y()+widget.height()<=window.height()


def answer(text):
    def click():
        dialog=app.activeModalWidget()
        check(isinstance(dialog,QMessageBox),'explicit prototype confirmation displayed')
        target=next(b for b in dialog.buttons() if b.text()==text)
        QTest.mouseClick(target,Qt.MouseButton.LeftButton)
    QTimer.singleShot(30,click)


windows=[]
try:
    check(app.platformName()=='windows','native Windows Qt rendering')
    available=app.primaryScreen().availableGeometry()
    normal_width=min(1220,available.width()-32)
    normal_height=max(480,min(800,available.height()-40))
    report['available_logical_size']=[available.width(),available.height()]
    scenes=[(s,s,normal_width,normal_height) for s in ('normal','many','empty','long','dirty','failure','todos','todo-edit')]
    scenes += [('narrow-dirty','dirty',640,min(600,normal_height)),('narrow-empty','empty',640,480),
               ('narrow-failure','failure',640,480),('narrow-todos','todos',640,480)]
    for theme in ('dark','light'):
        for name,scene,width,height in scenes:
            window=Preview(theme,scene);windows.append(window);window.resize(width,height);window.show();settle()
            check(window.width()==width and window.height()==height,f'{theme}/{name}: logical dimensions')
            check(contained(window,window.todo_button) and contained(window,window.journal_button),f'{theme}/{name}: view switch visible')
            if not scene.startswith('todo'):
                check(window.split.orientation()==Qt.Orientation.Horizontal,f'{theme}/{name}: record list remains left')
                check(contained(window,window.day) and contained(window,window.new_button),f'{theme}/{name}: date and new accessible')
                check(contained(window,window.save_button) and contained(window,window.delete_button),f'{theme}/{name}: bottom actions accessible')
                check(window.body.height()>=120,f'{theme}/{name}: usable body height')
                check(window.save_button.isEnabled()==(scene in ('dirty','failure')),f'{theme}/{name}: save enabled only for nonempty changes')
                if scene=='failure':
                    text=window.body.toPlainText();saved=window.original
                    QTest.mouseClick(window.save_button,Qt.MouseButton.LeftButton);settle()
                    check(window.failed and window.body.toPlainText()==text and window.original==saved,f'{theme}/{name}: failure retains input and saved text')
                if scene=='many':
                    check(window.records.count()==32 and window.records.verticalScrollBar().maximum()>0,f'{theme}/{name}: many records scroll')
                if scene=='long':check(window.body.verticalScrollBar().maximum()>0,f'{theme}/{name}: long text scrolls inside editor')
                if scene=='empty':check(window.empty.isVisible() and not window.delete_button.isEnabled(),f'{theme}/{name}: no selected record to delete')
            else:
                check(contained(window,window.todo_input) and contained(window,window.todo_add),f'{theme}/{name}: quick add accessible')
                check(not window.todo_add.isEnabled(),f'{theme}/{name}: blank add disabled')
                if scene=='todo-edit':check(window.todo_edit.isVisible() and window.todo_save.isEnabled(),f'{theme}/{name}: row editing visible')
            image=window.grab();file=output/f'{theme}-{name}.png'
            check(image.save(str(file)),f'{theme}/{name}: rendered capture saved')
            check(abs(image.devicePixelRatio()-float(args.scale))<.01,f'{theme}/{name}: physical pixel density')
            report['screens'].append({'file':file.name,'theme':theme,'scene':scene,'logical_size':[width,height],
                'pixel_size':[image.width(),image.height()],'dpr':image.devicePixelRatio(),
                'save_enabled':window.save_button.isEnabled() if not scene.startswith('todo') else None})
            window.hide();window.deleteLater();settle()
        # Exercise only this RAM prototype's existing transitions, never product DBs.
        w=Preview(theme,'dirty');windows.append(w);w.show();settle()
        before=w.body.toPlainText();w.change_mode('todo');w.change_mode('journal')
        check(w.body.toPlainText()==before and w.dirty(),f'{theme}: pane switches preserve input')
        answer('계속 작성');w.new_record();settle()
        check(w.body.toPlainText()==before,f'{theme}: keep-writing protects unsaved input')
        QTest.mouseClick(w.save_button,Qt.MouseButton.LeftButton);settle()
        check(w.original==before and not w.dirty(),f'{theme}: explicit RAM save clears dirty')
        w.body.insertPlainText('추가 내용')
        answer('계속 작성');w.day.setDate(w.day.date().addDays(-1));settle()
        check(w.current_day==DAY and w.dirty(),f'{theme}: rejected date change preserves date and text')
        w.hide();w.deleteLater();settle()
    report['passed']=True
finally:
    (output/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'passed':report['passed'],'screens':len(report['screens']),'checks':len(report['checks']),'scale':args.scale}))

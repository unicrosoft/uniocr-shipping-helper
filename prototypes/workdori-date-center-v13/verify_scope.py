"""Unaffected screens compared against the latest N01 clarification prototype."""
from pathlib import Path
import sys,json,hashlib
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('UI only')
sys.addaudithook(audit)
import app as ui
from PySide6.QtWidgets import QApplication,QPushButton
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-date-center-v13-20261119'
application=QApplication([]);ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);application.setFont(ui.tabular(font));checks=[]
def settle():
    for _ in range(3):application.processEvents();QTest.qWait(20)
def clean(s):
    if s.dialog:s.dialog.reject();settle()
    s.editor_dirty=False;s.comment_dirty=False;s.close();s.deleteLater();settle()
def images(s):
    # Compare equal active/focused states, including the entire dialog. Otherwise
    # only the inactive old dialog's close-button focus ring differs.
    if s.dialog:
        QApplication.setActiveWindow(s.dialog);s.dialog.activateWindow()
        s.dialog.findChild(QPushButton,'closeDialog').setFocus(Qt.FocusReason.OtherFocusReason)
    else:QApplication.setActiveWindow(s);s.activateWindow();s.setFocus()
    settle()
    return s.grab().toImage(),s.dialog.grab().toImage() if s.dialog else None
for code in ui.SCREENS:
    if code in {'N02','N03','N04','N08','N10','N11','N12','N13','N14','N15','N29'}:continue
    old=ui.base.Surface();new=ui.Surface()
    for s in (old,new):s.show();s.show_screen(code);settle();s.setFocus();settle()
    a,ma=images(old);b,mb=images(new);same=a==b
    modal=ma==mb
    checks.append(dict(name=code+' content and modal pixels unchanged',passed=same and modal));clean(old);clean(new)
sys.path.insert(0,str(ROOT/'scripts'));from module_manifest import manifest
checks.append(dict(name='product files unchanged',passed=manifest(ROOT)==json.loads((OUT/'product-before.json').read_text(encoding='utf-8'))['files']))
previous=json.loads((OUT/'previous-prototypes.json').read_text(encoding='utf-8'))
checks.append(dict(name='previous prototype files unchanged',passed=all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==v for p,v in previous.items())))
summary=dict(checks=checks,passed=sum(c['passed'] for c in checks),failed=sum(not c['passed'] for c in checks),platform='offscreen',scale=1,previous_files=len(previous),focus_policy='entire content and modal compared under identical active close-button focus')
(OUT/'scope-result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False));raise SystemExit(1 if summary['failed'] else 0)

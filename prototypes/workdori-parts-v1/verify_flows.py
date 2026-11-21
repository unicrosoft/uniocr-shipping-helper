"""Preview window navigation and close guards; synthetic and offscreen only."""
import json,sys
from pathlib import Path
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('UI-only verification')
sys.addaudithook(audit)
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'prototypes/workdori-date-center-v13'))
import app as ui
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
application=QApplication([]);ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);application.setFont(ui.tabular(font))
w=ui.Window();w.show();checks=[]
def settle():
    for _ in range(3):application.processEvents();QTest.qWait(25)
def check(name,ok):checks.append(dict(name=name,passed=bool(ok)))
for code in ('N01','N02','N10','N11','N12','N13','N22','N23','N24','N25','N28'):
    w.preview_selector.setCurrentIndex(list(ui.SCREENS).index(code));settle()
    check(code+' preview navigation',w.surface.current_code==code)
w.surface.show_screen('N15');settle();w.surface.journal_comment.setPlainText('닫기 전 보호할 합성 코멘트');w.close();settle()
check('close guards dirty comment',w.isVisible() and w.surface.dialog is not None)
w.surface.dialog.reject();settle();check('close cancellation retains comment',w.surface.journal_comment.toPlainText()=='닫기 전 보호할 합성 코멘트')
w.surface.save_comment();w.surface.show_screen('N20');settle();w.surface.editor_inputs['거래처명'].setText('닫기 전 합성 입력');w.surface.mark_dirty();w.close();settle()
check('close guards editor',w.isVisible() and set(w.surface.dialog.buttons)=={'continue','save'})
w.surface.dialog.reject();settle();check('editor input retained',w.surface.editor_inputs['거래처명'].text()=='닫기 전 합성 입력')
w.surface.request_save();settle();w.close();settle();check('normal close after explicit memory save',not w.isVisible())
out=Path(__file__).resolve().parents[2]/'output/design/workdori-parts-v1-20261120'
result=dict(checks=checks,passed=sum(c['passed'] for c in checks),failed=sum(not c['passed'] for c in checks),platform='offscreen',scale=1,exe=False)
(out/'window-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:result[k] for k in ('passed','failed')}))
raise SystemExit(1 if result['failed'] else 0)

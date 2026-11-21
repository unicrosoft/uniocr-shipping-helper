"""Opt-in frozen/source review QA, synthetic memory only; no product services."""
from pathlib import Path
import sys,json
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from uni_ui.design.assets import asset_manifest,load_fonts

def run(app,window,output):
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    result={'passed':False,'frozen':bool(getattr(sys,'frozen',False)),'scope':'UI-only memory demos',
            'business_data_used':False,'checks':[],'errors':[]}
    def check(value,name):
        result['checks'].append({'name':name,'passed':bool(value)})
        if not value:raise AssertionError(name)
    def settle():app.processEvents();QTest.qWait(30)
    def shot(name):settle();check(window.grab().save(str(root/(name+'.png'))),'capture '+name)
    def drive():
        try:
            check(len(load_fonts())==3,'three bundled font faces')
            check(asset_manifest()['files'],'bundled resource manifest')
            window.resize(1920,1009);shot('home')
            for index,spec in enumerate(window.menu.specs):
                b=window.menu.navigation.button(index);window.menu.sidebar_area.ensureWidgetVisible(b);settle()
                check(b.isVisible() and not b.visibleRegion().isEmpty(),'reachable '+spec.key)
                QTest.mouseClick(b,Qt.MouseButton.LeftButton);settle()
                check(window.menu.current_key==spec.key,'actual menu click '+spec.key);shot(spec.key)
            check('fixtures' not in sys.modules,'scoped fixture aliases restored')
            window.menu.select('journal');p=window.controllers['journal']
            check(p.activity.comment.toPlainText()=='','fresh launch resets synthetic comments')
            p.activity.comment.setPlainText('통합 검토 합성 코멘트')
            check(not window.menu.select('settings'),'dirty comment blocks navigation')
            check(p.dialog is not None,'unsaved prompt shown');shot('unsaved-journal')
            p.dialog.buttons['continue'].click();settle();check(p.comment_dirty,'continue preserves draft')
            window.menu.select('settings');p.dialog.buttons['save'].click();settle()
            check(window.menu.current_key=='settings','explicit memory save then navigation')
            s=window.controllers['settings'];s.confirm_restore();settle()
            check(s.dialog is not None,'fake restore confirmation');s.dialog.buttons['cancel'].click();settle()
            s.backup.selector.setCurrentIndex(1);s.confirm_restore();settle()
            check(s.dialog is not None and 'confirm' not in s.dialog.buttons,'damaged scene blocks approval')
            s.dialog.buttons['close'].click();settle()
            window.menu.select('journal');check(p.activity.comment.toPlainText()=='통합 검토 합성 코멘트','memory input retained after module return')
            check(not any(name in sys.modules for name in ('desktop_composition','ocr_runtime','shipping_store','work_calendar','work_journal')),'no production module import')
            check(len(window.controllers)==7,'one retained page for each of seven reviewed groups')
            result['passed']=True
        except Exception as exc:result['errors'].append(type(exc).__name__+': '+str(exc))
        finally:
            (root/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
            window.hide();app.exit(0 if result['passed'] else 1)
    QTimer.singleShot(100,drive)

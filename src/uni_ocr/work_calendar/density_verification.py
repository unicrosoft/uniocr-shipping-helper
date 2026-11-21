"""Opt-in native density checks, using the calendar probe's synthetic store."""
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from .editor import EventEditor
from .layout_verification import stable_assessment


def verify(page, host, theme, check, capture, settle):
    page.mode.setCurrentIndex(0)
    settle()
    check(page.density.compact, 'short calendar uses approved compact header '+theme)
    check(host.width()==640 and host.height()==480,'short integrated window keeps requested size '+theme)
    check(page.density.info.isVisibleTo(page), 'short calendar full guide reachable '+theme)
    page.month_list.setCurrentRow(0)
    settle()
    assessment=stable_assessment(page)
    assessment.update(theme=theme,context='native short integrated window')
    for value in assessment['findings']:
        if value['status'] in ('pass','fail'):
            check(value['status']=='pass','density '+value['name']+' '+theme)
    capture(host,'density-'+theme+'-month')
    writes=page.store.connection.total_changes
    old_status=page.status.text(),bool(page.status.property('failed'))
    page.show_error('합성 저장 오류 · 원문과 입력은 보존됩니다.\n이 안내는 전체 사유 확인 시험입니다.')
    check(page.density.status.isVisibleTo(page) and page.density.status.property('failed')
          and page.density.status.text()==page.status.text(),'short error status retained '+theme)
    observed=[]
    def dismiss_guide():
        box=QApplication.activeModalWidget()
        observed.append(isinstance(box,QMessageBox) and page.status.text() in box.text() and page.empty.text() in box.text())
        if box is not None:box.reject()
    QTimer.singleShot(80,dismiss_guide)
    page.density.info.click()
    check(observed==[True],'full error and guide text readable '+theme)
    if old_status[1]:page.show_error(old_status[0])
    else:page.message(old_status[0])
    date=page.date
    failures=[]
    def inspect_editor():
        editor=QApplication.activeModalWidget()
        try:
            check(isinstance(editor,EventEditor),'short existing real editor opens '+theme)
            title,body=editor.title.text(),editor.details.toPlainText()
            editor.title.setText(title+' · 미저장 시험')
            editor.details.setPlainText(body+'\n미저장 원문 보존')
            host.resize(700,500)
            settle()
            check(page.date is date and editor.dirty() and editor.title.text()==title+' · 미저장 시험'
                  and editor.details.toPlainText()==body+'\n미저장 원문 보존','layout resize retains unsaved editor '+theme)
            prompts=[]
            def keep_input():
                box=QApplication.activeModalWidget()
                from uni_ui.design import Prompt
                if isinstance(box,Prompt):
                    try:
                        prompts.append(list(box.buttons)==['confirm','cancel'] and
                                       box.buttons['confirm'].text()=='입력 버리기' and
                                       box.buttons['cancel'].text()=='취소' and box.buttons['cancel'].isDefault())
                        QTest.mouseClick(box.buttons['cancel'],Qt.MouseButton.LeftButton)
                    except Exception as exc:
                        failures.append(type(exc).__name__+': '+str(exc));prompts.append(False);box.reject()
                    return
                prompts.append(isinstance(box,QMessageBox))
                if isinstance(box,QMessageBox):
                    next(b for b in box.buttons() if box.buttonRole(b)==QMessageBox.ButtonRole.RejectRole).click()
                elif box is not None:box.reject()
            QTimer.singleShot(80,keep_input)
            editor.reject()
            check(prompts==[True] and editor.isVisible() and editor.dirty(),'cancel discard keeps unsaved input '+theme)
            editor.title.setText(title);editor.details.setPlainText(body);editor.reject()
        except Exception as exc:
            failures.append(str(exc))
            if editor is not None:editor.done(0)
    QTimer.singleShot(80,inspect_editor)
    page.edit_button.click()
    settle()
    check(not failures,'native short editor input guard '+theme)
    host.resize(640,480)
    settle()
    check(host.width()==640 and host.height()==480,'return to small window without enlargement '+theme)
    check(page.store.connection.total_changes==writes,'density and discarded edit never write records '+theme)
    return assessment

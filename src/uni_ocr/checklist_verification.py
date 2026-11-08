"""Synthetic-only native checklist exercise, shared by the opt-in information QA."""
from dataclasses import asdict
from pathlib import Path
from PySide6.QtCore import Qt,QPoint,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel
from menu_verification import choose_task_confirmation,choose_action


def exercise(application,window,root,check):
    w=window.workspace;identifier=w.current.id;task_id=w.current.tasks[1].id
    def click(area='name'):
        row=w.detail.task_rows[task_id];w.detail.ensureWidgetVisible(row);QTest.qWait(15)
        if area=='name':
            name=row.findChild(QLabel);point=name.mapTo(window,name.rect().center())
        elif area=='gap':point=row.mapTo(window,QPoint(w.detail.task_menu_buttons[task_id].x()-3,row.height()//2))
        else:
            toggle=w.detail.task_toggles[task_id];point=toggle.mapTo(window,toggle.rect().center())
        QTest.mouseClick(window.windowHandle(),Qt.MouseButton.LeftButton,pos=point);QTest.qWait(15)
    for width,height in ((1120,820),(720,500),(640,480)):
        window.resize(width,height);QTest.qWait(20)
        before=w.store.history(identifier)
        click()
        completed=w.store.get(identifier);history=w.store.history(identifier)
        check(completed.tasks[1].state=='done' and completed.tasks[1].completed_at,f'{width}: line label click completes and saves')
        check(len(history)==len(before)+1,f'{width}: row click saves once without a second toggle')
        def observe(dialog):
            check(w.detail.task_toggles[task_id].checkState()==Qt.CheckState.Checked,f'{width}: completed mark stays checked while asking')
            if width==1120:dialog.grab().save(str(Path(root)/'completion-reopen-confirmation.png'))
        choose_task_confirmation(application,w,click,accept=False,observe=observe)
        check(asdict(w.store.get(identifier))==asdict(completed) and w.store.history(identifier)==history,f'{width}: cancel keeps timestamp and history unchanged')
        choose_task_confirmation(application,w,lambda:click('circle'),answer='enter')
        check(asdict(w.store.get(identifier))==asdict(completed),f'{width}: default Enter safely cancels reopening')
        choose_task_confirmation(application,w,lambda:click('gap'))
        check(w.store.get(identifier).tasks[1].state=='pending' and not w.store.get(identifier).tasks[1].completed_at,f'{width}: accepted blank-line click reopens completed task')
        check(completed.tasks[1].completed_at in str(w.store.history(identifier)),f'{width}: prior completion time remains in history')
        click('circle')
        check(w.store.get(identifier).tasks[1].state=='done',f'{width}: original circle still completes immediately')
        choose_task_confirmation(application,w,lambda:QTest.keyClick(w.detail.task_toggles[task_id],Qt.Key.Key_Space),answer='escape')
        check(w.store.get(identifier).tasks[1].state=='done',f'{width}: keyboard Escape keeps completion')
        menu=w.detail.task_menu_buttons[task_id];w.detail.ensureWidgetVisible(menu);application.processEvents()
        unchanged=asdict(w.store.get(identifier));QTimer.singleShot(50,menu.menu().close)
        QTest.mouseClick(menu,Qt.MouseButton.LeftButton)
        check(asdict(w.store.get(identifier))==unchanged,f'{width}: opening ellipsis alone never toggles a task')
        choose_task_confirmation(application,w,lambda:choose_action(application,w.detail.task_menu_buttons[task_id],w.task_actions[task_id]['pending']))
        check(w.store.get(identifier).tasks[1].state=='pending',f'{width}: menu reopening uses the same confirmation')
        window.grab().save(str(Path(root)/f'checklist-row-{width}.png'))

"""Opt-in approved-UI QA on the caller's isolated synthetic calendar store."""
from dataclasses import asdict
import json
from PySide6.QtCore import Qt,QDate,QPoint,QRect,QTimer
from PySide6.QtTest import QTest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication,QMessageBox,QAbstractItemView
from .rules import Event,CalendarError
from .editor import EventEditor
from .views import OccurrenceDelegate
from .layout_verification import stable_assessment


def visible_checkbox_target(listing,excluded,selected_key,settle):
    """Prepare one visible nonselected row; two simultaneous rows are not required.

    This is QA input setup, before recording the scroll position. A viewport
    that cannot fit even one complete row remains a failure, never a skip.
    """
    candidates=[listing.item(i) for i in range(listing.count())
                if listing.item(i).data(Qt.ItemDataRole.UserRole).series not in excluded
                and listing.item(i).data(Qt.ItemDataRole.UserRole).key!=selected_key]
    def complete(item):return listing.viewport().rect().contains(listing.visualItemRect(item))
    for item in candidates:
        if complete(item):return item
    for item in candidates:
        listing.scrollToItem(item,QAbstractItemView.ScrollHint.PositionAtTop);settle()
        if complete(item):return item
    raise AssertionError('Calendar scroll QA cannot expose one complete nonselected checkbox row; no pass recorded.')


def verify(page,host,root,phase,check,capture,settle):
    s=page.store;p=page;layout_samples=[]
    def current(series,day='2026-11-15'):return next(r for r in s.occurrences(day,day) if r.series==series)
    if phase=='reopen':
        expected=json.loads((root/'approved-state.json').read_text(encoding='utf8'))
        for name,series in expected['ids'].items():
            value=current(series)
            check(value.done==expected['states'][name]['done'] and value.completed_at==expected['states'][name]['completed_at'],'fresh EXE occurrence state '+name)
        past=current(expected['repeat_id'],'2026-01-15')
        check(past.done and past.completed_at==expected['past_stamp'] and past.event.title=='이전 완료 보존 · 합성','fresh EXE prior completed repeat history')
        return layout_samples
    long_title=('등록된 제목 전체와 요청 내용을 그대로 보존하며 화면에서만 줄바꿈하는 긴 일정 제목 · 합성. '*4).strip()
    long_body='합성 원문 <b>문자 그대로</b>\n긴 본문과 전달 사항을 줄이지 않고 보관합니다.\n\n'*65
    ids={}
    for index in range(24):
        ids[str(index)]=s.add(Event(long_title if index==3 else f'UI 확인 일정 {index+1:02} · 합성','2026-11-09',long_body if index==3 else '합성 일정의 원문 내용입니다.',kind='daily'))
    single=s.add(Event('한 건인 날짜 · 합성','2025-06-01','하나의 원문'))
    p.mode.setCurrentIndex(2);p.date.setDate(QDate(2025,6,1));settle();check(p.day_list.count()==1,'one occurrence date')
    p.date.setDate(QDate(2020,2,29));settle();check(p.day_list.count()==0 and p.selected is None,'zero occurrences no ghost selection')
    p.date.setDate(QDate(2026,11,15));settle()
    def find(series,listing=None):
        listing=listing or p.day_list
        return next(listing.item(i) for i in range(listing.count()) if listing.item(i).data(Qt.ItemDataRole.UserRole).series==series)
    def mouse(item,listing=None,checkbox=False):
        listing=listing or p.day_list;listing.scrollToItem(item);settle();rect=listing.visualItemRect(item)
        point=OccurrenceDelegate.check_rect(rect).center() if checkbox else QPoint(rect.x()+65,rect.center().y())
        QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=point);settle()
    selected=find(ids['3']);p.day_list.scrollToItem(selected);settle();mouse(selected);before=s.connection.total_changes
    mouse(find(ids['4']));check(s.connection.total_changes==before,'native row selection never completes')
    choice=p.selected.key;mouse(find(ids['5']),checkbox=True)
    check(current(ids['5']).done and p.selected.key==choice,'native checkbox persists without selecting')
    check(not current(ids['4']).done,'selected row remains incomplete')
    # A complete and an explicit reopen both survive the next independent process.
    p.day_list.scrollToItem(find(ids['6']));settle();mouse(find(ids['6']),checkbox=True)
    p.day_list.scrollToItem(find(ids['6']));settle();mouse(find(ids['6']),checkbox=True)
    check(not current(ids['6']).done and not current(ids['6']).completed_at,'native explicit completion release persisted')
    check(not current(ids['5'],'2026-11-16').done,'native completion does not complete other dates')
    p.day_list.verticalScrollBar().setValue(p.day_list.verticalScrollBar().maximum()//2);settle()
    selection=p.selected.key
    target=visible_checkbox_target(p.day_list,(ids['5'],ids['6']),selection,settle)
    target_value=target.data(Qt.ItemDataRole.UserRole);was_done=current(target_value.series).done
    scroll=p.day_list.verticalScrollBar().value()
    capture(host,'approved-scroll-before');mouse(target,checkbox=True)
    check(current(target_value.series).done!=was_done,'scroll target checkbox persists actual occurrence change')
    check(p.day_list.verticalScrollBar().value()==scroll and p.selected.key==selection,'native checkbox keeps scroll and previous selection')
    capture(host,'approved-scroll-after');p.date.setDate(QDate(2026,11,16));settle()
    check(p.day_list.verticalScrollBar().value()==0 and p.selected is None,'native new date resets scroll and invalid selection')
    capture(host,'approved-date-reset');p.date.setDate(QDate(2026,11,15));settle()
    check(p.day_list.verticalScrollBar().value()==0,'return date starts at top')
    p.day_list.setCurrentItem(find(ids['3']));settle();original=p.selected
    real=s.set_done
    def fail(*_):raise CalendarError('합성 저장 실패 · 기존 상태 유지')
    try:
        s.set_done=fail;mouse(find(ids['3']),checkbox=True)
        check(current(ids['3'])==original and p.selected.key==original.key and p.status.property('failed'),'native failure never claims completion')
    finally:s.set_done=real
    # Actual recurring editor/delete UI, with a completed prior occurrence.
    repeat_id=s.add(Event('이전 완료 보존 · 합성','2026-01-15','이전 내용',kind='monthly'))
    p.date.setDate(QDate(2026,1,15));settle();item=find(repeat_id);p.day_list.scrollToItem(item);settle();mouse(item,checkbox=True)
    past_stamp=current(repeat_id,'2026-01-15').completed_at
    p.date.setDate(QDate(2026,11,15));settle();p.day_list.setCurrentItem(find(repeat_id));errors=[]
    def edit():
        editor=QApplication.activeModalWidget()
        try:
            check(isinstance(editor,EventEditor),'approved actual recurring edit modal')
            editor.title.setText('이후 수정 · 합성');editor.save_button.click()
        except Exception as exc:
            errors.append(str(exc))
            if editor:editor.done(0)
    QTimer.singleShot(80,edit);p.edit_button.click();settle();check(not errors,'recurring edit saves through original editor')
    check(p.selected.series==repeat_id and p.selected.event.title=='이후 수정 · 합성','edited occurrence stays selected')
    def accept_delete():
        box=QApplication.activeModalWidget()
        from uni_ui.design import Prompt
        if isinstance(box,Prompt):
            try:
                check(list(box.buttons)==['confirm','cancel'] and box.buttons['confirm'].text()=='삭제' and
                      box.buttons['cancel'].text()=='취소' and box.buttons['cancel'].isDefault(),
                      'following deletion keeps explicit delete cancel and safe default')
                QTest.mouseClick(box.buttons['confirm'],Qt.MouseButton.LeftButton)
            except Exception as exc:errors.append(str(exc));box.reject()
            return
        if not isinstance(box,QMessageBox):
            errors.append('Missing deletion confirmation')
            if box is not None:box.reject()
            return
        next(b for b in box.buttons() if box.buttonRole(b)==QMessageBox.ButtonRole.AcceptRole).click()
    QTimer.singleShot(80,accept_delete);p.delete_button.click();settle();check(not errors,'following delete explicit confirmation')
    check(p.selected is None and not p.delete_button.isEnabled(),'deleted selection becomes valid none')
    past=current(repeat_id,'2026-01-15')
    check(past.done and past.completed_at==past_stamp and past.event.title=='이전 완료 보존 · 합성','repeat edit delete preserves old completed title and timestamp')
    check(not any(r.series==repeat_id for r in s.occurrences('2026-12-15','2026-12-15')),'following deletion excludes later recurrence only')
    for theme in ('dark','light'):
        host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
        host.setWindowFlag(Qt.WindowType.FramelessWindowHint);host.showFullScreen();settle()
        p.date.setDate(QDate(2026,11,15));p.mode.setCurrentIndex(0);settle();p.seed_ratios();settle()
        p.month_list.setCurrentItem(find(ids['3'],p.month_list));settle()
        check(p.month_list.count()>=24,'approved many occurrences in month')
        assessment=stable_assessment(p);assessment['theme']=theme;layout_samples.append(assessment)
        for finding in assessment['findings']:
            if finding['status'] in ('pass','fail'):
                check(finding['status']=='pass',finding['name'])
        capture(host,'approved-'+theme+'-month')
        p.month_detail.document.verticalScrollBar().setValue(p.month_detail.document.verticalScrollBar().maximum());settle()
        capture(host,'approved-'+theme+'-month-body')
        p.mode.setCurrentIndex(1);settle();columns=[(w.parentWidget().x(),w.parentWidget().width()) for w in p.week.columns]
        gap=p.week.columns[0].parentWidget().width()+1
        gap_image=p.week.content.grab().toImage();ratio=gap_image.devicePixelRatio()
        check(gap_image.pixelColor(round(gap*ratio),round(60*ratio))==QColor(p.theme.background),'actual weekly column gap follows theme '+theme)
        if not p.week_detail.expanded:p.week_detail.fold.click();settle()
        capture(host,'approved-'+theme+'-week-expanded')
        p.week_detail.fold.click();settle();capture(host,'approved-'+theme+'-week-collapsed')
        check(columns==[(w.parentWidget().x(),w.parentWidget().width()) for w in p.week.columns],'actual fold preserves seven column widths')
        p.week_detail.fold.click();settle();p.mode.setCurrentIndex(2);settle()
        check(long_title in p.details.toPlainText() and long_body in p.details.toPlainText(),'actual full literal title and body preserved')
        capture(host,'approved-'+theme+'-day')
        # Date and selection survive a view cycle; no additional DB writes for navigation.
        key=p.selected.key;writes=s.connection.total_changes
        for mode in (0,1,2):p.mode.setCurrentIndex(mode);settle()
        check(p.selected.key==key and s.connection.total_changes==writes,'actual three view cycle preserves selection without writes')
        host.showNormal();host.setWindowFlag(Qt.WindowType.FramelessWindowHint,False);host.resize(640,480);host.show();settle()
        for mode,name in enumerate(('month','week','day')):
            p.mode.setCurrentIndex(mode);settle();capture(host,'approved-'+theme+'-small-'+name)
            for control in (p.edit_button,p.delete_button,p.new_button,p.date,p.mode):
                check(control.isVisible() and host.rect().contains(QRect(control.mapTo(host,QPoint()),control.size())),'approved small fixed action '+name)
            if mode==1:
                check(p.week.horizontalScrollBar().maximum()>0 and len({w.parentWidget().y() for w in p.week.columns})==1,'small week still horizontal seven columns')
                p.week_detail.fold.click();settle();capture(host,'approved-'+theme+'-small-week-collapsed');p.week_detail.fold.click();settle()
        from .density_verification import verify as verify_density
        layout_samples.append(verify_density(p,host,theme,check,capture,settle))
    expected={'ids':{'done':ids['5'],'reopened':ids['6']},'states':{name:asdict(current(series)) for name,series in {'done':ids['5'],'reopened':ids['6']}.items()},'repeat_id':repeat_id,'past_stamp':past_stamp}
    (root/'approved-state.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf8')
    return layout_samples

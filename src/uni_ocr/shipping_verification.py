"""Opt-in Windows/source/frozen QA. Only generated records and an explicitly supplied DB."""
from qa_company import synthetic_proofs
from qa_company import synthetic_company
from dataclasses import asdict
import json
from pathlib import Path
import time

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog


def exercise(root, application, window, check):
    from capture_verification import fixture_image
    from shipping_store import Shipment, Item
    root = Path(root)
    workspace = window.workspace

    def wait(predicate, seconds=90):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            application.processEvents()
            if predicate(): return
            time.sleep(.01)
        raise AssertionError('shipping verification timed out')

    def editor(action, fill):
        from menu_verification import drive_editor
        drive_editor(application,workspace,action,fill)

    window.show()
    application.processEvents()
    check(window.pages.currentIndex() == 0 and workspace is not None, 'starts with daily shipping workspace')
    check(workspace.day.date().toString('yyyy-MM-dd') == time.strftime('%Y-%m-%d'), 'today selected on launch')
    check(not workspace.rows, 'isolated fresh database has no automatic sample records')
    selected = workspace.day.date().toString('yyyy-MM-dd')
    tomorrow = workspace.day.date().addDays(1).toString('yyyy-MM-dd')

    def fill(dialog):
        dialog.inputs['customer'].setText('합성 출고 거래처')
        dialog.inputs['recipient'].setText('가상 수신인')
        dialog.inputs['loading_place'].setText('가상 상차지')
        dialog.inputs['unloading_place'].setText('가상 하차지')
        dialog.inputs['arrival_request'].setText('오전 중 도착 요청')
        dialog.inputs['driver'].setText('가상 기사')
        dialog.urgent.setChecked(True)
        dialog.loading.known.setChecked(True)
        dialog.loading.day.setDate(workspace.day.date())
        dialog.loading.time_known.setChecked(True)
        dialog.transport.setCurrentIndex(dialog.transport.findData('own'))
        dialog.tabs.setCurrentIndex(1)
        dialog.add_item(Item('합성 품목', '2박스+3개', '상자'))
        dialog.add_item(Item('추가 품목', '1.5', 'kg'))
        dialog.tabs.setCurrentIndex(3)
        dialog.special.setPlainText('가상 취급 유의사항')
        dialog.memo.setPlainText('외부 전송 없는 합성 메모')
    from menu_verification import choose_action
    editor(lambda:choose_action(application,workspace.request_button,workspace.new_action),fill)
    record = workspace.current
    identifier = record.id
    check(len(workspace.rows) == 1 and len(record.items) == 2, 'multiple items count as one shipping record')
    check(record.request_date == record.loading_date == selected, 'same request and loading day deduplicated')
    check('익일' in workspace.info.toPlainText() and record.unloading_date == '', 'urgent missing delivery date asks for confirmation without guessing')
    check(record.memo_created_at and record.memo_updated_at, 'memo timestamps recorded')
    check('★ 긴급' in workspace.list_widget.item(0).text(), 'urgent visible in list')

    workspace.show_section('tasks')
    synthetic_proofs(window.store,record)
    last = record.tasks[-1]
    workspace.detail.ensureWidgetVisible(workspace.detail.task_toggles[last.id]);application.processEvents()
    QTest.mouseClick(workspace.detail.task_toggles[last.id],Qt.MouseButton.LeftButton)
    application.processEvents()
    record = workspace.current
    check(record.tasks[-1].state == 'done' and record.tasks[0].state == 'pending', 'checklist can complete last item first')
    completed_at = record.tasks[-1].completed_at
    check(bool(completed_at) and record.status == 'active', 'task completion time saved without automatically completing shipment')
    from menu_verification import choose_action
    control=workspace.detail.task_menu_buttons[record.tasks[1].id]
    workspace.detail.ensureWidgetVisible(control);application.processEvents()
    choose_action(application,control,workspace.task_actions[record.tasks[1].id]['na'])
    application.processEvents()
    check(workspace.current.tasks[1].state == 'na', 'not-applicable checklist state persists independently')

    def modify(dialog):
        dialog.loading.day.setDate(workspace.day.date().addDays(1))
        dialog.tabs.setCurrentIndex(2)
        dialog.tasks.item(0, 0).setText('요청서 공유 수정')
        dialog.tasks.item(2, 2).setCheckState(Qt.CheckState.Checked)
        dialog.add_task()
        dialog.tasks.item(dialog.tasks.rowCount() - 1, 0).setText('기사와 직접 통화')
        dialog.tabs.setCurrentIndex(3)
        dialog.memo.setPlainText('두 번째 합성 메모')
    editor(workspace.edit_button, modify)
    # Moving loading day removes this row from the original day's schedule.
    # Verify the save and exclusion before following the existing next-day UI.
    check(workspace.current is None and not workspace.rows,'changed loading date leaves original calendar day even though request date is unchanged')
    record = window.store.get(identifier)
    check(record.loading_date == tomorrow and len(record.tasks) == 6, 'schedule and custom checklist saved')
    check(record.tasks[0].title == '요청서 공유 수정' and record.tasks[2].excluded, 'checklist edit and exclusion preserved')
    check(record.tasks[-2].completed_at == completed_at, 'editing preserves earlier task completion time')
    check(record.request_date==selected,'schedule edit never overwrites the original request date')
    workspace.next.click()
    check(len(workspace.rows) == 1 and workspace.current.id == identifier, 'same shipment discoverable by changed loading day')
    check(selected in workspace.history.toPlainText() and tomorrow in workspace.history.toPlainText(), 'history shows both old and new schedule dates')
    check('외부 전송 없는 합성 메모' in workspace.history.toPlainText(), 'previous memo available in history')
    workspace.previous.click()
    check(not workspace.rows and workspace.current is None,'returning to request day does not restore a future scheduled shipment')
    workspace.next.click()
    check(workspace.current.id==identifier,'return to actual loading day before further edits')

    editor(workspace.edit_button, lambda dialog: dialog.status.setCurrentIndex(dialog.status.findData('completed')))
    check(workspace.current.status == 'completed', 'explicit completed shipment state saved')
    def cancel(dialog):
        dialog.status.setCurrentIndex(dialog.status.findData('cancelled'))
        dialog.cancel_reason.setText('가상 요청으로 취소')
    editor(workspace.edit_button, cancel)
    check(workspace.current.cancel_reason == '가상 요청으로 취소' and workspace.current.cancelled_at, 'cancel reason and time recorded')
    check(len(window.store.history(identifier)) >= 6 and len(workspace.rows) == 1, 'cancelled record and previous progress retained')
    window.search_button.click()
    workspace.filter_buttons['active'].click()
    check(not workspace.rows, 'active filter excludes cancelled records')
    workspace.filter_buttons['cancelled'].click()
    check(len(workspace.rows) == 1, 'cancelled filter retrieves history')
    workspace.filter_buttons[''].click()
    window.store.save(synthetic_company(Shipment(customer='일정 미정 합성 건')))
    workspace.scope.setCurrentIndex(workspace.scope.findData('undated'))
    check(len(workspace.rows) == 1 and workspace.current.customer == '일정 미정 합성 건', 'all dates unknown remain accessible')
    workspace.scope.setCurrentIndex(workspace.scope.findData('all'))
    for query in ('합성 품목', '가상 기사', '가상 상차지', '가상 하차지', '두 번째 합성 메모', tomorrow, '취소'):
        workspace.search.setText(query)
        workspace.refresh()
        check(len(workspace.rows) == 1 and workspace.current.id == identifier, 'global search: ' + query)
    workspace.search.clear()
    workspace.refresh()
    check(len(workspace.rows) == 2, 'global search includes historical and undated records')

    backup = window.store.backup(root / 'synthetic-backup.sqlite3')
    current = window.store.get(identifier)
    expected = asdict(current)
    current.memo = '백업 이후 임시 내용'
    window.store.save(synthetic_company(current))
    recovery = window.store.restore(backup)
    check(asdict(window.store.get(identifier)) == expected and recovery.is_file(), 'backup restore with pre-restore recovery copy')
    workspace.refresh()

    # New card layout and the user-confirmed advisory rule; all records are synthetic.
    complete = window.store.save(synthetic_company(Shipment(customer='가상 일정 확정 출고',request_date=selected,
        loading_date=selected,loading_time='09:00',unloading_date=tomorrow,arrival_request='오전 중',
        items=[Item('합성 포장재','12','상자')],driver='가상 기사')))
    incomplete = window.store.save(synthetic_company(Shipment(customer='가상 정보 확인 출고',request_date=selected,loading_date=selected,urgent=True,
        items=[Item('합성 자재','3','묶음')])))
    window.store.save(synthetic_company(Shipment(customer='가상 완료 출고',request_date='2026-09-14',status='completed',
        items=[Item('합성 완료 품목','2','상자')])))
    window.shipping_button.click()
    workspace.day.setDate(workspace.day.date().addDays(-1))
    check(workspace.day.date().toString('yyyy-MM-dd')==selected,'daily card checks use the original selected schedule date')
    check(workspace.pending_card.value.text()=='1','confirmation count uses missing information, excludes cancelled/completed')
    check(workspace.active_card.value.text()=='2','progress count remains independent from missing-information count')
    check(workspace.rows[0]['id']==complete.id,
          'same loading day uses confirmed loading time before unspecified time without urgent override')
    check(next(row for row in workspace.rows if row['id']==complete.id)['morning_dispatch_on_date'],
          'next-morning dispatch advisory remains separate from loading-time display order')
    workspace.daily_list.setCurrentRow(next(i for i,row in enumerate(workspace.rows) if row['id']==incomplete.id))
    workspace.show_section('tasks')
    application.processEvents()
    check(workspace.detail.task_page.isVisible(),'existing task navigation reveals the checklist in the current responsive work panel')
    task=incomplete.tasks[0]
    toggle=workspace.detail.task_toggles[task.id]
    workspace.detail.ensureWidgetVisible(toggle)
    application.processEvents()
    QTest.mouseClick(toggle,Qt.MouseButton.LeftButton)
    check(window.store.get(incomplete.id).tasks[0].state=='done','round checklist control immediately persists completion')
    check(workspace.pending_card.value.text()=='1','finishing a task does not fill missing dates or change confirmation count')
    application.processEvents()
    panel_sizes=workspace.splitter.sizes()
    window.search_button.click()
    workspace.search.clear()
    workspace.scope.setCurrentIndex(workspace.scope.findData('all'))
    workspace.filter_buttons[''].click()
    workspace.refresh()
    check(len(workspace.rows)==5,'dedicated global search includes all days and unknown schedules')
    first=workspace.search_list.item(0)
    QTest.mouseClick(workspace.search_list.viewport(),Qt.MouseButton.LeftButton,
                     pos=workspace.search_list.visualItemRect(first).center())
    check(workspace.detail_panel.isVisible(),'search card unfolds the detail panel')
    workspace.close_detail.click()
    check(not workspace.detail_panel.isVisible(),'search detail can be collapsed')
    workspace.filter_buttons['completed'].click()
    check(len(workspace.rows)==1 and workspace.current.status=='completed','visible status tabs filter completed history')
    workspace.filter_buttons['cancelled'].click()
    check(len(workspace.rows)==1 and workspace.current.id==identifier,'visible status tabs retrieve cancellation history')
    workspace.filter_buttons[''].click()
    check(all(workspace.search_list.itemWidget(workspace.search_list.item(i)) is None
              for i in range(workspace.search_list.count())),'result cards use delegate painting without per-row child widgets')
    window.shipping_button.click()
    application.processEvents()
    restored_sizes=workspace.splitter.sizes()
    check(abs(restored_sizes[0]/sum(restored_sizes)-panel_sizes[0]/sum(panel_sizes))<.01,
          'returning from search restores relative daily panel widths after Qt layout settles')

    # The shell must preserve original OCR, shortcuts, and capture clipboard behavior.
    window.start(None, 0, image=fixture_image((901, 401)))
    wait(lambda: not window.busy)
    check(window.pages.currentIndex() == 1 and any(w.text == 'Hello' for w in window.view.words), 'existing local OCR runs inside new shell')
    hello = next(i for i, word in enumerate(window.view.words) if word.text == 'Hello')
    point = window.view.mapFromScene(window.view.polygons[hello].boundingRect().center())
    QTest.mouseDClick(window.view.viewport(), Qt.MouseButton.LeftButton, pos=point)
    wait(lambda: application.clipboard().text() == 'Hello')
    check(application.clipboard().text() == 'Hello', 'OCR double-click still copies original text')
    window.view.select([i for i, word in enumerate(window.view.words) if word.text in ('Hello', 'world')])
    window.activateWindow()
    check(QTest.qWaitForWindowActive(window,3000),'OCR window active before native keyboard copy')
    window.view.setFocus()
    check(window.view.hasFocus(),'OCR view owns keyboard focus before Ctrl+C')
    QTest.keyClick(window.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    wait(lambda: application.clipboard().text() == 'Hello world')
    check(application.clipboard().text() == 'Hello world', 'OCR Ctrl+C still copies original selection')
    ocr_state = (tuple(window.view.words), set(window.view.selected), window.view.transform().m11(), window.worker.document)
    window.shipping_button.click()
    window.search_button.click()
    workspace.search.setText('native-copy')
    workspace.search.selectAll()
    workspace.search.setFocus()
    QTest.keyClick(workspace.search, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    wait(lambda: application.clipboard().text() == 'native-copy')
    check(application.clipboard().text() == 'native-copy', 'shipping text fields keep native Ctrl+C')
    # Prepare and verify the system clipboard before testing native Paste. A single Qt
    # setText can fail while Windows is processing the preceding clipboard change.
    window.copy_text('native-paste')
    wait(lambda: '복사했습니다' in window.status.text() or '복사에 실패' in window.status.text())
    check('복사했습니다' in window.status.text() and application.clipboard().text()=='native-paste',
          'system clipboard fixture is ready before native paste')
    QTest.keyClick(workspace.search, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    check(workspace.search.text() == 'native-paste', 'shipping text fields keep native Ctrl+V')
    window.ocr_button.click()
    check((tuple(window.view.words), set(window.view.selected), window.view.transform().m11(), window.worker.document) == ocr_state,
          'switching workspace preserves OCR state and document')
    window.shipping_button.click()
    window.capture_window_state = window.windowState()
    window.capture_completed(None, '캡처를 취소했습니다.')
    check(window.pages.currentIndex() == 0 and window.worker.document is ocr_state[3], 'cancelled capture preserves shipping view and OCR document')
    window.capture_completed(fixture_image((901, 401)), '')
    wait(lambda: not window.busy)
    wait(lambda: application.clipboard().image().width()==901,seconds=3)
    check(window.pages.currentIndex() == 1 and application.clipboard().image().size().width() == 901, 'successful capture returns to OCR and copies image')
    window.shipping_button.click()
    workspace.refresh()
    # Since 3.40 these secondary counters remain available through the tools menu.
    summary_action=next(a for a in workspace.tools_menu.actions() if a.text()=='목록 요약 표시')
    window.show();window.activateWindow();application.processEvents()
    check(QTest.qWaitForWindowActive(window,3000),'shipping window active before native tools menu')
    if not summary_action.isChecked():choose_action(application,workspace.tools_button,summary_action)
    available = window.screen().availableGeometry()
    desktop_size = (max(640, min(1120, available.width()-24)), max(480, min(820, available.height()-48)))
    for width, height in (desktop_size, (640, 480)):
        window.resize(width, height)
        application.processEvents()
        workspace.workbench.detail_tab.click()
        application.processEvents()
        check(window.width() == width and window.height() == height, f'workspace fits logical {width}x{height}')
        for caption,card in (('출고',workspace.total_card),('확인 필요',workspace.pending_card),('진행',workspace.active_card)):
            check(card.isVisible() and card.height()<32,caption+' compact count remains readable')
        check(workspace.backup_action in workspace.tools_menu.actions(),'backup remains available in tools menu')
        check(workspace.new_action in workspace.request_button.menu().actions(),'manual registration remains in the registration menu')
        for control in (workspace.day, workspace.request_button, workspace.tools_button, workspace.total_card,
                        workspace.compact_record if width<820 else workspace.list_widget, workspace.detail):
            check(control.isVisible() and control.width() > 0 and control.height() > 0, f'{control.metaObject().className()} usable at {width}x{height}')
        if width<820:
            check(not workspace.daily_list_panel.isVisible() and workspace.compact_record.count()==len(workspace.rows),
                  'compact calendar selector preserves every scheduled record at narrow width')
        check(workspace.splitter.width() <= workspace.width(), f'panels stay within workspace at {width}x{height}')
        window.grab().save(str(root / f'shipping-{width}x{height}.png'))
        window.search_button.click()
        workspace.search.clear()
        workspace.scope.setCurrentIndex(workspace.scope.findData('all'))
        workspace.filter_buttons[''].click()
        workspace.refresh()
        workspace.collapse_search()
        application.processEvents()
        check(workspace.search.isVisible() and workspace.search_list.isVisible() and len(workspace.rows)==5,
              f'search usable with populated cards at {width}x{height}')
        window.grab().save(str(root / f'search-{width}x{height}.png'))
        window.shipping_button.click()
    return identifier, expected


def run(destination):
    from shipping_app import ShippingWindow
    from shipping_store import ShippingStore
    from hotkey_settings import HotkeySettings
    from startup_verification import isolated_startup
    root = Path(destination).resolve()
    root.mkdir(parents=True, exist_ok=False)
    application = QApplication.instance() or QApplication([])
    report = {'passed': False, 'checks': [], 'data': 'synthetic only'}
    window = None
    def check(condition, label):
        if not condition: raise AssertionError(label)
        report['checks'].append(label)
    try:
        window = ShippingWindow(HotkeySettings(root/'settings.ini'), database_path=root/'synthetic.sqlite3',
                                enable_tray=False, startup_manager=isolated_startup())
        identifier, expected = exercise(root, application, window, check)
        window.request_exit()
        deadline = time.monotonic() + 90
        while window.thread.isRunning() and time.monotonic() < deadline:
            application.processEvents()
            time.sleep(.01)
        application.processEvents()
        check(not window.thread.isRunning() and window.store.connection is None, 'OCR worker and shipping database close cleanly')
        window = ShippingWindow(HotkeySettings(root/'settings.ini'), database_path=root/'synthetic.sqlite3',
                                enable_tray=False, startup_manager=isolated_startup())
        check(asdict(window.store.get(identifier)) == expected, 'relaunch restores full shipping data and history')
        check(len(window.store.history(identifier)) >= 6, 'relaunch retains cancellation and earlier schedule history')
        report['passed'] = True
    except Exception as exc:
        report['error'] = type(exc).__name__ + ': ' + str(exc)
    finally:
        if window is not None:
            window.request_exit()
            deadline = time.monotonic() + 90
            while window.thread.isRunning() and time.monotonic() < deadline:
                application.processEvents()
                time.sleep(.01)
            application.processEvents()
        application.clipboard().clear()
        (root/'shipping-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if report['passed'] else 1

"""Opt-in real UI scope checks; only explicit synthetic QA directories are used."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
import json,sys
from PySide6.QtCore import QDate,QTimer,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox


@contextmanager
def answer(value):
    timer=QTimer();timer.setInterval(15)
    def tick():
        dialog=QApplication.activeModalWidget()
        if isinstance(dialog,QMessageBox) and dialog.button(value):dialog.button(value).click()
    timer.timeout.connect(tick);timer.start()
    try:yield
    finally:timer.stop()


def exercise(app,composition,root,check,settle,shot):
    from shipping_store import Shipment,Item
    from proof_queue_data import capture
    from delivery_storage import read
    from shipping_ui import ShipmentEditor
    w=composition.shipping.workspace;s=composition.store;host=composition.host
    day='2034-06-21'
    def add(name,**changes):
        values=dict(customer=name,shipping_company='jiwoo',request_date='2034-06-01',
            loading_date='2034-06-19',loading_time='16:00',unloading_date='2034-06-20',arrival_request='오전 중',
            loading_place='충북 음성 합성 상차장',unloading_place='서울 합성 창고',
            special='합성 특이사항 원문\n조회로 변경하지 않습니다.',items=[Item('합성 종이컵','4','박스','합성 규격','원문 비고')])
        values.update(changes);return s.save(Shipment(**values))
    past=add('지난 하차 미확인 합성',loading_date='2033-05-01',unloading_date='2033-05-02')
    visitor=add('지난 방문 미확인 합성',shipment_type='visit',visit_date='2034-06-20',visit_start='14:00',visit_place='합성 방문 장소')
    future=add('접수만 당일인 미래 합성',request_date=day,loading_date='2034-06-24',unloading_date='2034-06-25')
    unknown=add('일정 미정 등록 합성',request_date=day,loading_date='',loading_time='',unloading_date='')
    preparation=add('기존 익일 오전 준비 합성',loading_date='2034-06-22',loading_time='11:00',unloading_date='2034-06-22')
    today_visit=add('당일 방문 합성',shipment_type='visit',visit_date=day,visit_start='10:00',visit_place='합성 방문 장소')
    originals={r.id:asdict(s.get(r.id)) for r in (past,visitor,future,unknown,preparation,today_visit)}
    w.day.setDate(QDate(2034,6,21));w.set_dashboard_filter('all');settle()
    check(len(w.rows)==4 and future.id not in {r['id'] for r in w.rows},'schedule excludes receipt-only future and missing schedules')
    check(w.dashboard.cards['all'].caption.text()=='선택일 일정','approved schedule card caption')
    check(preparation.id in {r['id'] for r in w.dashboard_groups['dispatch']},'legacy next-morning preparation remains independently available')
    QTest.mouseClick(w.dashboard.cards['delivery'],Qt.MouseButton.LeftButton);settle()
    ids=[r['id'] for r in w.rows]
    check(len(ids)==4 and {past.id,visitor.id,today_visit.id}<=set(ids),'native card includes all-period normal and visit unconfirmed deliveries')
    check(w.dashboard.cards['delivery'].hint.text()=='지난 2\n선택일 2','visible past and selected-day breakdown')
    check(capture(s,w.review_scope)==tuple(ids),'continuous review uses exactly the visible scope and order')
    check(w.day_scope_caption.startswith(day+'까지 전체 기간') and w.day_scope_label.toolTip()==w.day_scope_caption,'scope label explains inclusive boundary')
    check(all(r.get('delivery_scope_caption') for r in w.rows),'past status is displayed without asserting actual transport delay')
    host.showNormal();area=host.screen().availableGeometry()
    host.resize(max(640,min(1920,area.width()-32)),max(480,min(1080,area.height()-48)));settle()
    if composition.mode=='menu':host.theme_choice.setCurrentIndex(0)
    else:
        from uni_ui.workspace import THEMES
        composition.shipping.apply_workspace_theme(THEMES['dark'])
    settle();shot(host,'scope-dark-delivery')
    for card in (w.dashboard.cards['delivery'],):
        check(card.rect().contains(card.hint.geometry()) and card.hint.isVisible(),'delivery breakdown fits the native card')
    if composition.mode=='menu':host.theme_choice.setCurrentIndex(1)
    else:
        from uni_ui.workspace import THEMES
        composition.shipping.apply_workspace_theme(THEMES['light'])
    settle();shot(host,'scope-light-delivery')
    for index in range(w.daily_list.count()):
        if w.daily_list.item(index).data(Qt.ItemDataRole.UserRole)==past.id:w.daily_list.setCurrentRow(index);break
    before=asdict(s.get(past.id))
    with answer(QMessageBox.StandardButton.No):w.confirm_delivery(past.id)
    check(past.id in {r['id'] for r in w.rows} and not read(s,past.id)['completed_at'],'cancel delivery confirmation keeps pending record')
    with answer(QMessageBox.StandardButton.Yes):w.confirm_delivery(past.id)
    check(past.id not in {r['id'] for r in w.rows} and len(w.rows)==3,'explicit confirmation updates list and count')
    check(bool(read(s,past.id)['completed_at']) and asdict(s.get(past.id))==before,'delivery timestamp separate from original shipment and tasks')
    editor=ShipmentEditor(s,s.get(visitor.id),w);w.editor=editor;editor.memo.setPlainText('보호할 미저장 합성 메모');editor.open();settle()
    selected=w.selected_id
    w.set_dashboard_filter('all');w.day.setDate(QDate(2034,6,22))
    check(w.dashboard_filter=='delivery' and w.day.date()==QDate(2034,6,21) and w.selected_id==selected,'card and date changes vetoed while editing')
    with answer(QMessageBox.StandardButton.Cancel):editor.reject()
    check(editor.isVisible() and editor.memo.toPlainText()=='보호할 미저장 합성 메모','cancel close retains unsaved memo')
    with answer(QMessageBox.StandardButton.Discard):editor.reject()
    w.editor=None;editor.deleteLater();settle()
    check(s.get(visitor.id).memo=='','discard did not silently save input')
    w.focus_registered(future);check(w.mode=='day' and w.day.date()==QDate(2034,6,24) and w.current.id==future.id,'future registration focuses confirmed schedule instead of receipt day')
    w.focus_registered(unknown);check(w.mode=='search' and w.current.id==unknown.id,'undated registration remains reachable through all inquiry')
    w.day.setDate(QDate(2034,6,21));w.set_dashboard_filter('all');settle();shot(host,'scope-schedule')
    QTest.mouseClick(w.dashboard.cards['delivery'],Qt.MouseButton.LeftButton);settle()
    host.resize(640,480);settle();shot(host,'scope-narrow-delivery')
    check(w.compact_record.isVisible() and '까지 미확인' in w.compact_record.currentText(),'narrow scope and shipment selection remain reachable')
    check({key:asdict(s.get(key)) for key in originals}==originals,'queries preserve originals item specs notes and checklist history')
    expected=dict(synthetic_only=True,mode=composition.mode,day=day,confirmed_id=past.id,
        confirmed_at=read(s,past.id)['completed_at'],delivery_ids=[r['id'] for r in w.rows],originals=originals)
    (root/'scope-expected.json').write_text(json.dumps(expected,ensure_ascii=False,indent=2),encoding='utf8')


def run(app,output,mode,phase):
    if phase=='create':
        from three_column_probe import run as create
        return create(app,output,mode,scope_checks=True)
    root=Path(output).resolve()
    expected=json.loads((root/'scope-expected.json').read_text(encoding='utf8'))
    previous=json.loads((root/'result.json').read_text(encoding='utf8'))
    if not expected['synthetic_only'] or expected['mode']!=mode or not previous['passed'] or previous['business_database_used']:
        raise ValueError('Reopen requires a successful tagged synthetic create run')
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from work_calendar.probe import finish_verification
    from delivery_storage import read
    from proof_queue_data import capture
    report=dict(passed=False,frozen=bool(getattr(sys,'frozen',False)),business_database_used=False,mode=mode,checks=[],errors=[])
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('Synthetic reopen database outside QA root')
    sys.addaudithook(audit)
    def check(value,name):
        report['checks'].append(dict(name=name,passed=bool(value)))
        if not value:raise AssertionError(name)
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class RunBackend:
        def read(self):return None
        def write(self,_):raise AssertionError('No startup preference changes in QA')
    def observe(composition,guard):
        def drive():
            try:
                w=composition.shipping.workspace;s=composition.store
                w.clock=lambda:datetime(2034,6,21,10);w.day.setDate(QDate(2034,6,21));w.set_dashboard_filter('delivery')
                check([r['id'] for r in w.rows]==expected['delivery_ids'],'fresh process preserves remaining delivery scope and order')
                check(capture(s,w.review_scope)==tuple(expected['delivery_ids']),'fresh process review identities match card scope')
                check(read(s,expected['confirmed_id'])['completed_at']==expected['confirmed_at'],'explicit delivery timestamp persists after restart')
                check({key:asdict(s.get(key)) for key in expected['originals']}==expected['originals'],'shipment originals items and tasks unchanged after restart')
                check(s.connection.execute('PRAGMA user_version').fetchone()[0]==10,'shipping DB10 unchanged after restart')
                check(s.connection.execute('PRAGMA quick_check').fetchone()[0]=='ok','synthetic database integrity')
            except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:finish_verification(app,composition,report)
        QTimer.singleShot(100,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'synthetic.sqlite3',
        startup_manager=WindowsStartup(backend=RunBackend()),enable_tray=False,namespace='DayScopeQA',
        guard_factory=Guard,observer=observe,journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3')
    report['passed']=code==0 and not report['errors']
    (root/'reopen.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return 0 if report['passed'] else 1

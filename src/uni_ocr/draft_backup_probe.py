"""Opt-in synthetic UI coverage used by the full, closed-restore EXE probe."""
from contextlib import closing
from copy import deepcopy
from PySide6.QtCore import QDate
from shipping_store import Shipment, Item
from shipping_ui import ShipmentEditor
from kpp_movement_ui import MovementEditor
from reference_ui import ReferenceEditor
from catalog_ui import CatalogEditor
from work_journal.page import TodoPane, EntriesPane
from work_calendar.editor import EventEditor
from uni_data.drafts import DraftStore, draft_path, validate_file


def forms(m):
    return {
        'shipment': ShipmentEditor(m.store, Shipment()),
        'kpp': MovementEditor(m.store),
        'place_form': ReferenceEditor(m.store, 'places'),
        'price_form': CatalogEditor(m.store, 'prices'),
        'todo': TodoPane(m.journal_store),
        'entry': EntriesPane(m.journal_store),
        'event': EventEditor(m.calendar_store, '2026-11-30', m.calendar),
    }


def dispose(app, widgets):
    # These are synthetic form instances, not the user's current editors.
    for w in widgets.values():
        w.hide()
        w.deleteLater()
    app.processEvents()


def seed(app, m, check, capture):
    widgets = forms(m)
    result = {}
    try:
        d = widgets['shipment']
        d.memo.setPlainText('  합성 출고 임시 메모\n원문 그대로  ')
        d.add_item(Item('합성 미확인 컵', '12?', '박스', '확인 전'))
        d.loading.day.setDate(QDate(2027, 2, 3))
        widgets['kpp'].quantity.setText('12?')
        widgets['kpp'].memo.setPlainText('합성 KPP 연결 전 메모')
        for key, value in dict(address='합성 연결 전 주소', contact='합성 담당', phone='000-0000', memo='  장소 메모  ').items():
            widgets['place_form'].inputs[key].setText(value)
        widgets['price_form'].inputs['amount'].setText('0')
        widgets['price_form'].inputs['note'].setText('  합성 단가 근거  ')
        widgets['todo'].new_text.setText('  합성 임시 할 일  ')
        widgets['entry'].day.setDate(QDate(2026, 10, 20))
        widgets['entry'].body.setPlainText('  합성 임시 업무일지\n본문 보존  ')
        d = widgets['event']
        d.details.setPlainText('합성 제목 미정 일정\n반복과 색상 보존')
        d.kind.setCurrentIndex(d.kind.findData('monthly'))
        d.colors.buttons['pink'].click()
        for kind, d in widgets.items():
            session = d.draft_session
            before = deepcopy(session.capture())
            # Incomplete primary-save routing, including unlinked parent forms.
            if kind in ('shipment', 'kpp', 'place_form', 'price_form', 'event'):
                check(d.save_button.text() == '임시 저장', kind + ' incomplete primary save is explicit draft')
                d.save_button.click()
            else:
                session.save()
            check(session.current is not None, kind + ' UI working copy durably saved')
            check(session.capture() == before, kind + ' save preserves raw inputs')
            result[kind] = dict(role=session.role, row=deepcopy(session.current))
        check(validate_file(draft_path(m.store.path, 'shipping'))['version'] == 2,
              'unlinked copies use approved shipping draft format 2')
        check(bool(list((draft_path(m.store.path, 'shipping').parent/'before-format2').glob('*/manifest.json'))),
              'draft format migration leaves pre-conversion backup')
        widgets['place_form'].show()
        capture(widgets['place_form'], 'unlinked-place-copy')
    finally:
        dispose(app, widgets)
    return result


def verify(app, m, saved, check, capture, *, changed=False):
    from work_draft_index import DraftIndex
    from work_draft_browser import DraftBrowser
    from work_storage_guide_ui import StorageGuideDialog
    index = DraftIndex(m.store, journal=m.journal_store.path, calendar=m.calendar_store.path)
    rows, errors = index.collect()
    check(not errors and {r.kind for r in rows if r.family == 'working'} == set(saved),
          'all seven working kinds appear together without normal-record conversion')
    widgets = forms(m)
    try:
        for kind, d in widgets.items():
            expected = deepcopy(saved[kind]['row'])
            if changed and kind == 'todo':
                expected['payload']['values']['text'] = '합성 복원 전 변경한 임시 할 일'
            with closing(DraftStore(d.draft_session.owner, d.draft_session.role, create=False)) as store:
                row = store.get(expected['id'])
                check(row['payload'] == expected['payload'] and row['state'] == 'draft',
                      kind + ' persisted copy remains separate and exact')
            check(d.draft_session.apply(row), kind + ' copy reopens in actual editor')
            actual = d.draft_session.capture()
            values = deepcopy(expected['payload']['values'])
            if kind == 'shipment':
                values['record']['id'] = actual['record']['id']
            check(actual == values, kind + ' raw form values round-trip after launch/restore')
        check(not widgets['place_form'].inputs['customer_id'].currentData()
              and not widgets['price_form'].inputs['customer_id'].currentData()
              and not widgets['price_form'].inputs['product_id'].currentData(),
              'unlinked parent fields never acquire guessed references')
        check(not m.store.movements.list(), 'draft KPP is not a posted movement')
        browser = DraftBrowser(None, index, lambda *_: None)
        browser.show()
        capture(browser, 'all-module-working-copies')
        browser.hide(); browser.deleteLater()
        guide = StorageGuideDialog(None, index.owners, settings_path=m.backups.paths['settings'])
        guide.show()
        for i, key in enumerate(('location', 'history', 'backup')):
            guide.tabs.setCurrentIndex(i)
            check(guide.pages[key].isReadOnly() and bool(guide.pages[key].toPlainText()), 'read-only storage guide ' + key)
            capture(guide, 'storage-guide-' + key)
        guide.hide(); guide.deleteLater()
    finally:
        dispose(app, widgets)


def change_copy(m, saved):
    row = saved['todo']['row']
    value = deepcopy(row['payload'])
    value['values']['text'] = '합성 복원 전 변경한 임시 할 일'
    with closing(DraftStore(m.journal_store.path, 'journal', create=False)) as s:
        s.save('todo', value, basis=row['basis'], source_ref=row['source_ref'],
               identifier=row['id'], revision=row['revision'], title='합성 복원 전 변경')

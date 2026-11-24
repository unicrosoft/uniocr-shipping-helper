"""Connect the draft overview to existing editors; no business save shortcuts."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from PySide6.QtWidgets import QApplication
from uni_data.drafts import DraftStore,DraftError
from work_draft_index import DraftIndex
from work_draft_browser import DraftBrowser


class DraftManager:
    def __init__(self,parent,shipping,*,journal_owner=None,calendar_owner=None,journal_page=None,calendar_page=None,navigate=lambda _:None,refresh=lambda _:None,settings_path=None):
        self.parent=parent;self.shipping=shipping;self.index=DraftIndex(shipping,journal=journal_owner,calendar=calendar_owner)
        self.journal_page=journal_page;self.calendar_page=calendar_page;self.navigate=navigate;self.refresh=refresh;self.dialog=None;self.editor=None
        self.settings_path=settings_path

    def show(self):
        if self.dialog is not None:self.dialog.raise_();self.dialog.activateWindow();return
        if QApplication.activeModalWidget() is not None:return
        d=self.dialog=DraftBrowser(self.parent,self.index,self.resume,settings_path=self.settings_path)
        try:
            d.exec()
            if d.after:self.navigate(d.after)
        finally:self.dialog=None;d.deleteLater()

    def resume(self,item,parent):
        if not item.resumable:raise DraftError('반영 결과를 확인할 자료입니다. 자동으로 다시 적용하지 않습니다.')
        row=item.record;store=self.shipping
        if item.family=='working':
            role='journal' if item.kind in ('todo','entry') else 'calendar' if item.kind=='event' else 'shipping'
            if not Path(self.index.owners[role]).is_file():raise DraftError('원래 업무 저장소를 찾지 못했습니다. 새로 만들지 않고 임시 자료를 보존합니다.')
            with closing(DraftStore(self.index.owners[role],role,create=False)) as drafts:
                if drafts.get(row['id'])!=row:raise DraftError('보관본이 다른 창에서 변경됐습니다. 새로고침 후 다시 선택해 주세요.')
            if role=='journal':
                from work_draft_navigation import resume_journal
                if self.journal_page is None:raise DraftError('이 실행 화면에는 업무일지 모듈이 연결되어 있지 않습니다.')
                return 'journal' if resume_journal(self.journal_page(),row,parent) else None
            if item.kind in ('place_form','price_form'):
                category='places' if item.kind=='place_form' else 'prices'
                repo=store.references if item.kind=='place_form' else store.catalog
                record=repo.get(category,row['source_ref']) if row['source_ref'] else None
                if item.kind=='place_form':
                    from reference_ui import ReferenceEditor
                    editor=ReferenceEditor(store,category,record,parent=parent)
                else:
                    from catalog_ui import CatalogEditor
                    editor=CatalogEditor(store,category,record,parent)
            elif item.kind=='shipment':
                from shipping_ui import ShipmentEditor
                from shipping_store import Shipment
                editor=ShipmentEditor(store,store.get(row['source_ref']) if row['source_ref'] else Shipment(),parent)
                from shipping_design import style_editor
                style_editor(editor)
            elif item.kind=='kpp':
                from kpp_movement_ui import MovementEditor
                editor=MovementEditor(store,parent,store.movements.get(row['source_ref']) if row['source_ref'] else None)
            else:
                from work_calendar.editor import EventEditor
                from work_drafts import form_values,stored_date
                if self.calendar_page is None:raise DraftError('이 실행 화면에는 달력 모듈이 연결되어 있지 않습니다.')
                page=self.calendar_page();old=row['basis']['record'];occurrence=None
                if row['source_ref']:
                    if not old:raise DraftError('원래 일정 연결을 확인하지 못했습니다. 보관본은 유지합니다.')
                    occurrence=next((r for r in page.store.occurrences(old['date'],old['date']) if r.series==old['series']),None)
                    if occurrence is None or asdict(occurrence)!=old:raise DraftError('원래 일정이 변경되거나 삭제됐습니다. 보관본은 유지하고 현재 일정을 먼저 확인해 주세요.')
                day=form_values(row)['event']['anchor'];stored_date(day)
                editor=EventEditor(page.store,day,page,item=occurrence)
            try:
                if not editor.draft_session.apply(row):return None
                self.editor=editor;editor.exec();changed=bool(editor.saved)
            finally:self.editor=None;editor.deleteLater()
            if item.kind=='event' and changed:page.refresh()
        else:
            if item.family in ('reference','catalog'):
                repo=store.references if item.family=='reference' else store.catalog
                latest=repo.get(item.kind,row['id'])
                if latest!=row:raise DraftError('자료가 다른 창에서 변경됐습니다. 새로고침 후 다시 선택해 주세요.')
                if item.family=='reference':
                    from reference_ui import ReferenceEditor
                    editor=ReferenceEditor(store,item.kind,row,parent=parent)
                else:
                    from catalog_ui import CatalogEditor
                    editor=CatalogEditor(store,item.kind,row,parent)
            else:
                latest=store.pallets.document(row['id'])
                if latest!=row:raise DraftError('전표가 다른 창에서 변경됐습니다. 새로고침 후 다시 선택해 주세요.')
                from pallet_ui import AJEditor
                editor=AJEditor(store,row,parent)
            self.editor=editor
            try:editor.exec();changed=bool(editor.saved)
            finally:self.editor=None;editor.deleteLater()
        if changed:self.refresh(item)
        return None

    def may_leave(self):
        if self.editor is not None:
            self.editor.reject()
            if self.editor.isVisible():return False
        if self.dialog is not None:self.dialog.reject()
        return True

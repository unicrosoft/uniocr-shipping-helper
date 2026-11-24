"""Resume in the existing journal pane, restoring all input if loading fails."""
from copy import deepcopy
from contextlib import closing
from PySide6.QtCore import QSignalBlocker,Qt
from uni_data.drafts import DraftError


def snapshot(pane,kind):
    names=('selected','rows','editing') if kind=='todo' else ('selected','rows','current_day','original','save_failed','failure_label')
    return dict(attrs={k:deepcopy(getattr(pane,k)) for k in names},values=deepcopy(pane.draft_session.capture()),
        new= pane.new_text.text() if kind=='todo' else None,edit=pane.edit_text.text() if kind=='todo' else None,
        day=pane.day.date() if kind=='entry' else None,status=pane.status.text(),failed=pane.status.property('failed'),
        current=deepcopy(pane.draft_session.current),initial=deepcopy(pane.draft_session.initial),scroll=pane.list.verticalScrollBar().value())


def restore(pane,kind,state):
    for k,v in state['attrs'].items():setattr(pane,k,v)
    with QSignalBlocker(pane.list):
        pane.list.clear()
        for row in pane.rows.values():pane.append(row)
        for i in range(pane.list.count()):
            if pane.list.item(i).data(Qt.ItemDataRole.UserRole)==pane.selected:pane.list.setCurrentRow(i);break
        else:pane.list.setCurrentRow(-1)
    if kind=='todo':pane.new_text.setText(state['new']);pane.edit_text.setText(state['edit'])
    else:
        with QSignalBlocker(pane.day):pane.day.setDate(state['day'])
        pane.body.setPlainText(state['values']['text']);pane.fill()
        with QSignalBlocker(pane.list):
            for i in range(pane.list.count()):
                if pane.list.item(i).data(Qt.ItemDataRole.UserRole)==pane.selected:pane.list.setCurrentRow(i);break
    pane.draft_session.current=state['current'];pane.draft_session.initial=state['initial']
    pane.buttons();pane.status.setProperty('failed',state['failed']);pane.status.setText(state['status'])
    pane.status.style().unpolish(pane.status);pane.status.style().polish(pane.status)
    pane.list.verticalScrollBar().setValue(state['scroll'])


def resume_journal(page,row,parent):
    from work_drafts import form_values,stored_date
    from reference_ui import confirm
    if row['kind'] not in ('todo','entry') or row['state']!='draft':raise DraftError('이 보관본은 현재 입력창에서 다시 적용할 수 없습니다. 원기록을 확인해 주세요.')
    kind=row['kind'];pane=page.todo if kind=='todo' else page.entries;session=pane.draft_session
    with closing(session.store()) as store:
        if store.get(row['id'])!=row:raise DraftError('보관본이 다른 창에서 변경됐습니다. 새로고침 후 다시 선택해 주세요. 현재 입력은 유지합니다.')
    values=form_values(row);source=row['source_ref'] or None
    if kind=='todo':rows={r['id']:r for r in pane.store.todos()}
    else:
        day=row['basis']['record']['day'] if source else values['day'];date=stored_date(day)
        rows={r['id']:r for r in pane.store.entries(day)}
    if source:
        # The existing journal uses integer keys; working-copy references are
        # canonical strings. Match an actual row, never infer or create a key.
        source=next((key for key in rows if str(key)==row['source_ref']),None)
        if source is None:raise DraftError('원기록을 찾지 못했습니다. 임시 자료는 보존합니다. 원기록부터 확인해 주세요.')
    relevant={k:rows[source][k] for k in (('id','text','done') if kind=='todo' else ('id','day','text'))} if source else None
    if row['basis']!={'record':relevant}:raise DraftError('원기록이 변경됐습니다. 임시 자료는 유지하고 자동 적용하지 않습니다.')
    has_input=pane.has_input() if kind=='todo' else pane.dirty()
    if has_input and not confirm(parent,'현재 입력 보호','현재 이 입력란의 내용을 임시 저장하지 않고 선택한 보관본을 불러올까요?','불러오기'):return False
    state=snapshot(pane,kind)
    try:
        pane.rows=rows;pane.selected=source
        with QSignalBlocker(pane.list):
            pane.list.clear()
            for record in rows.values():pane.append(record)
            pane.list.setCurrentRow(next((i for i,r in enumerate(rows.values()) if r['id']==source),-1))
        if kind=='todo':
            pane.editing=bool(source);pane.edit_text.setText(rows[source]['text'] if source else '');pane.buttons()
        else:
            pane.current_day=day
            with QSignalBlocker(pane.day):pane.day.setDate(date)
            pane.load(source);pane.fill()
            with QSignalBlocker(pane.list):
                pane.list.setCurrentRow(next((i for i,r in enumerate(rows.values()) if r['id']==source),-1))
        if not session.apply(row):restore(pane,kind,state);return False
    except Exception:
        restore(pane,kind,state);raise
    page.tabs.setCurrentIndex(0 if kind=='todo' else 1)
    return True

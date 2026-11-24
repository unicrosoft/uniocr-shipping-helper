"""Presence proposals for existing required fields; never replace validation."""


def present(value):
    return value is not None and (bool(value.strip()) if isinstance(value,str) else True)


def shipment(d,session):
    from shipping_store import DEFAULT_TASKS
    def text(table,r,c):
        item=table.item(r,c);return item.text() if item else ''
    def missing():
        values=[]
        if d.customer_required and not present(d.inputs['customer'].text()):values.append('거래처')
        if not d.record.version and not present(d.shipping_company.currentData()):values.append('출고 회사')
        if d.status.currentData()=='cancelled' and not present(d.cancel_reason.text()):values.append('취소 사유')
        values.extend(f'품목 {r+1} 이름' for r in range(d.items.rowCount()) if not present(text(d.items,r,0)))
        values.extend(f'체크리스트 {r+1} 업무명' for r in range(d.tasks.rowCount()) if not present(text(d.tasks,r,0)))
        return values
    def constructed():
        # A new row emits itemChanged before its remaining cells/widgets exist.
        return (all(d.items.item(r,c) is not None for r in range(d.items.rowCount()) for c in range(5))
                and all(d.tasks.item(r,0) is not None and d.tasks.item(r,2) is not None and d.tasks.cellWidget(r,1) is not None for r in range(d.tasks.rowCount())))
    def content():
        # A supplied partial record is input too. Conversely, internal IDs or
        # an empty reference snapshot are not user content in a new blank form.
        p=session.capture();r=p['record']
        if any(present(c.text()) for c in d.inputs.values()):return True
        if any(present(v) for v in (r['memo'],r['special'],r['cancel_reason'],d.reference_contact.text(),d.reference_phone.text(),r['shipping_company'])):return True
        if r['urgent'] or r['status']!='active' or r['transport']!='unknown' or r['dispatch_method']!='unknown' or r['shipment_type']!='general':return True
        if any(present(v) for item in r['items'] for v in item.values()):return True
        tasks=[(t['title'],t['state'],t['excluded']) for t in r['tasks']]
        if tasks!=[(title,'pending',False) for title in DEFAULT_TASKS]:return True
        return any(v['known'] for v in p['dates'].values()) or p['dates']!=session.empty['dates']
    session.has_content=content
    signals=[*(c.textChanged for c in d.inputs.values()),d.shipping_company.currentIndexChanged,d.status.currentIndexChanged,
             d.cancel_reason.textChanged,d.special.textChanged,d.memo.textChanged,d.urgent.toggled,d.shipment_type.currentIndexChanged,
             d.dispatch_method.currentIndexChanged,d.transport.currentIndexChanged,d.reference_contact.textChanged,d.reference_phone.textChanged,
             d.items.itemChanged,d.tasks.itemChanged,d.items.model().rowsRemoved,d.tasks.model().rowsRemoved]
    signals.extend(d.tasks.cellWidget(r,1).currentIndexChanged for r in range(d.tasks.rowCount()))
    panel=d.calculation_panel
    signals.extend([panel.unit_price.textChanged,panel.amount.textChanged,panel.note.textChanged,panel.manual.toggled])
    for key in ('request_date','loading','unloading','visit_date','visit_start','visit_end'):
        c=getattr(d,key);signals.append(c.known.toggled)
        if hasattr(c,'day'):signals.append(c.day.dateChanged)
        if hasattr(c,'time'):signals.append(c.time.timeChanged)
        if getattr(c,'time_known',None) is not None:signals.append(c.time_known.toggled)
    session.route(d.save_button,missing,signals=signals,ready_enabled=constructed,can_draft=lambda:constructed() and session.can_save())


def movement(d,session):
    controls=[('우리 업체',d.company),('거래처',d.customer),('납품 장소',d.place)]
    texts=[('파레트 종류',d.pallet_kind),('규격',d.size),('수량',d.quantity)]
    def missing():
        result=[name for name,c in controls if not present(c.currentData())]
        result.extend(name for name,c in texts if not present(c.text()))
        if not d.day.date().isValid():result.append('출납 날짜')
        if not present(d.kind.currentData()):result.append('출고/회수 구분')
        if d.record and not present(d.why.text()):result.append('정정 사유')
        return result
    session.route(d.save_button,missing,signals=[*(c.currentIndexChanged for _,c in controls),*(c.textChanged for _,c in texts),d.kind.currentIndexChanged,d.day.dateChanged,d.memo.textChanged,d.why.textChanged])


def calendar(d,session):
    def missing():
        result=[]
        if not present(d.title.text()):result.append('일정명')
        if not d.date.date().isValid():result.append('기준 날짜')
        if not present(d.kind.currentData()):result.append('반복 주기')
        if d.kind.currentData()=='weekly' and d.weekday.currentIndex()<0:result.append('반복 요일')
        return result
    session.route(d.save_button,missing,signals=[d.title.textChanged,d.date.dateChanged,d.kind.currentIndexChanged,d.weekday.currentIndexChanged,d.details.textChanged,d.colors.changed])


def journal(pane,session,kind):
    if kind=='todo':
        session.route(pane.save_button,lambda:[] if present(pane.edit_text.text()) else ['할 일'],
            signals=[pane.edit_text.textChanged],can_draft=lambda:pane.selected is not None and pane.dirty() and session.can_save(),
            ready_enabled=lambda:pane.selected is not None and pane.dirty())
    else:
        def missing():
            result=[]
            if not present(pane.body.toPlainText()):result.append('업무일지 내용')
            if not pane.day.date().isValid():result.append('기록 날짜')
            return result
        session.route(pane.save_button,missing,signals=[pane.body.textChanged,pane.day.dateChanged],
            ready_enabled=pane.dirty,ready_text=lambda:'새 기록 저장' if pane.selected is None else '변경 저장')

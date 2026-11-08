"""Arrange existing review controls around source-filled values and remaining checks."""
from shipping_widgets import label
from shipping_ui import FIELD_LABELS
from visit_shipping import is_visit

def arrange(dialog):
    dialog._review_arranged=True
    dialog.review_labels={}
    proposal=dict(dialog.classification_source.get('proposed',{}))
    dialog.review_proposal=proposal
    dialog.review_year_estimates=dict(dialog.classification.year_estimates)
    dialog.review_date_provenance=dict(dialog.classification.date_provenance)
    # A requested refill is an assignment; the original extraction archive stays intact.
    from request_dates import read_estimates,read_provenance,BASIS_CAPTIONS
    from shipping_store import ShippingError
    for assignment in dialog.assignments:
        if not isinstance(assignment,dict) or assignment.get('method')!='reclassification':continue
        evidence=assignment.get('evidence',{})
        if not isinstance(evidence,dict) or not isinstance(evidence.get('proposed'),dict):continue
        try:
            estimates=read_estimates(evidence.get('year_estimates',{}))
            traces=read_provenance(evidence.get('date_provenance',{}))
        except (ValueError,TypeError):raise ShippingError('연도 추정 근거를 확인하지 못했습니다. 기존 출고와 원문은 유지합니다.') from None
        for key in assignment.get('fields',[]):
            if key in ('request_date','loading_date','unloading_date','visit_date') and evidence['proposed'].get(key)==getattr(dialog.record,key):
                proposal[key]=evidence['proposed'][key]
                dialog.review_year_estimates.pop(key,None)
                if key in estimates:dialog.review_year_estimates[key]=estimates[key]
                if key in traces:dialog.review_date_provenance[key]=traces[key]
        for key,entry in traces.items():
            if entry['reason']=='year_boundary' and not getattr(dialog.record,key):dialog.review_date_provenance[key]=entry
    from shipment_editor_layout import EditorLayout
    dialog.editor_layout=EditorLayout(dialog,review=True)
    dialog.review_summary=label()
    dialog.review_summary.setObjectName('reviewSummary')
    dialog.intro.parentWidget().layout().insertWidget(1,dialog.review_summary)
    def update(*_):
        record=dialog.value();missing=[];automatic_count=0
        visiting=is_visit(record)
        for key in (('visit_date','visit_start') if visiting else ('loading_date','loading_time','unloading_date','arrival_request')):
            if not getattr(record,key):missing.append(FIELD_LABELS[key])
        if not record.version and not record.shipping_company:missing.append('출고 회사')
        for key,title in dialog.review_labels.items():
            original={'shipping_company':'출고 회사 · 직접 선택','dispatch_method':'배차 수단'}.get(key,FIELD_LABELS.get(key,key))
            value=getattr(record,key,'')
            if key=='loading_date':
                original='상차일·상차시간'
                empty=not record.loading_date or not record.loading_time
            else:empty=not value or (key in ('transport','dispatch_method') and value=='unknown')
            required_key=key in (('visit_date','visit_start') if visiting else ('loading_date','unloading_date','arrival_request'))
            required_key=required_key or (key=='shipping_company' and not record.version)
            matched=bool(value) and not (key=='transport' and value=='unknown') and not (key=='shipment_type' and value=='general') and proposal.get(key)==value and key not in ('status','urgent','cancel_reason','shipping_company','dispatch_method')
            if matched:automatic_count+=1
            text='확인 필요' if empty and required_key else '선택 · 미입력' if empty else '자동 입력' if matched else '입력됨'
            if key=='unloading_place' and empty and dialog.destination_items:text='후보 확인 필요'
            if key=='loading_date' and record.loading_date and not record.loading_time:text=('자동 날짜 · ' if matched else '')+'시간 확인 필요'
            year_reference=dialog.review_year_estimates.get(key) if matched else None
            trace=dialog.review_date_provenance.get(key,{})
            boundary=not value and trace.get('reason')=='year_boundary'
            if year_reference:
                text='접수 연도 추정'+(' · 시간 확인 필요' if key=='loading_date' and not record.loading_time else '')
                title.setToolTip(f'문서에 연도가 없어 접수 기준일 {year_reference}의 연도로 추정했습니다. 원문을 확인하고 수정할 수 있습니다.')
            else:title.setToolTip('')
            if trace and (boundary or (matched and trace.get('value')==value)):
                title.setToolTip(BASIS_CAPTIONS[trace['kind']]+' · 기준일 '+(trace['reference_date'] or '확인 필요')+
                    '\n원문 날짜: '+(' / '.join(trace['raw_values']) or '없음'))
                if trace['kind']=='context':title.setToolTip(title.toolTip()+'\n참고한 문서 연도: '+', '.join(map(str,sorted({e['year'] for e in trace['year_evidence']}))))
            if boundary:
                text='연도 확인 필요'
                title.setToolTip('12월에 접수한 연도 없는 1월 일정입니다. 올해·다음 해로 자동 확정하지 않았습니다.\n'+title.toolTip())
            title.setText(original+' · '+text)
            title.setStyleSheet('color:#a44520;font-weight:600;' if boundary or year_reference or (empty and required_key) else 'color:#188245;' if matched else '')
        dialog.review_summary.setText('자동 입력 '+str(automatic_count)+'항목 · '+('필수 확인 '+str(len(missing))+'항목: '+' · '.join(missing) if missing else '필수 정보 확인됨'))
        dialog.review_summary.setToolTip('연도 없음은 접수 연도로 추정하되, 12월 접수의 1월 일정은 연도 확인이 필요합니다. 월·일 없음은 미정입니다. 날짜 항목의 안내에서 개별 판단 근거와 원문을 확인할 수 있습니다.')
        if record.status=='cancelled':dialog.review_optional.open()
    for edit in dialog.inputs.values():edit.textChanged.connect(update)
    for c in (dialog.request_date,dialog.loading,dialog.unloading,dialog.visit_date):
        c.known.toggled.connect(update);c.day.dateChanged.connect(update)
        if c.time_known:c.time_known.toggled.connect(update);c.time.timeChanged.connect(update)
    dialog.transport.currentIndexChanged.connect(update);dialog.status.currentIndexChanged.connect(update)
    dialog.shipping_company.currentIndexChanged.connect(update);dialog.dispatch_method.currentIndexChanged.connect(update)
    dialog.shipment_type.currentIndexChanged.connect(update)
    for clock in (dialog.visit_start,dialog.visit_end):clock.known.toggled.connect(update);clock.time.timeChanged.connect(update)
    dialog.autofill_button.clicked.connect(update);update()

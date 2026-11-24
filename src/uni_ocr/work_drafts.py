"""GUI working-copy boundary. Storage has no Qt; adapters own actual form values."""
from contextlib import closing
from copy import deepcopy
import _uni_data_library  # Resolve the same local library in standalone modules.
from PySide6.QtWidgets import QPushButton,QMenu,QDialog,QVBoxLayout,QListWidget,QPlainTextEdit,QDialogButtonBox
from uni_data.drafts import DraftStore,DraftError,draft_path
from uni_ui.design import apply_design,AutomaticSaveAction
from PySide6.QtCore import QDate,QTime,QSignalBlocker

def normalized(v):
    if isinstance(v,str):return v.strip()
    if isinstance(v,list):return [normalized(x)for x in v]
    if isinstance(v,dict):return {k:normalized(x)for k,x in v.items()}
    return v


def same_shape(value,template):
    """Input shape only: incomplete strings remain valid working-copy values."""
    if type(value) is not type(template):raise DraftError('임시 입력의 항목 형식이 맞지 않습니다. 보관본은 유지합니다.')
    if isinstance(template,dict):
        if set(value)!=set(template):raise DraftError('임시 입력의 항목 구성이 맞지 않습니다. 보관본은 유지합니다.')
        for key in template:same_shape(value[key],template[key])


def form_values(row):
    p=row['payload']
    if set(p)!={'form_version','values'} or type(p['form_version']) is not int or p['form_version']!=1 or not isinstance(p['values'],dict):
        raise DraftError('이 임시 입력 형식은 현재 화면에서 불러올 수 없습니다. 보관본은 유지합니다.')
    return p['values']


def stored_date(value):
    result=QDate.fromString(value,'yyyy-MM-dd')
    if not result.isValid() or result.toString('yyyy-MM-dd')!=value:raise DraftError('임시 입력의 날짜 형식을 확인하지 못했습니다.')
    return result


def stored_time(value):
    result=QTime.fromString(value,'HH:mm')
    if not result.isValid() or result.toString('HH:mm')!=value:raise DraftError('임시 입력의 시각 형식을 확인하지 못했습니다.')
    return result

class DraftSession:
    def __init__(self,widget,owner,role,kind,capture,restore,source,basis,notify,preview,*,clean=lambda:None,preflight=lambda:None,original_basis=None,on_refresh=lambda:None):
        self.widget=widget;self.owner=owner;self.role=role;self.kind=kind;self.capture=capture;self.restore=restore;self.source=source;self.basis=basis;self.notify=notify;self.preview=preview;self.clean=clean;self.preflight=preflight
        self.original_basis=original_basis or basis
        self.on_refresh=on_refresh
        self.current=None;self.applying=None;self.has_content=None;self.initial=deepcopy(capture());self.empty=deepcopy(self.initial);self.button=QPushButton('임시 작성',widget);self.button.setMinimumHeight(48)
        self.button.setAccessibleName('임시 작성 저장·불러오기');self.button.setToolTip('미완성 입력을 따로 보관합니다. 정상 기록·업무 완료는 변경하지 않습니다.')
        menu=QMenu(self.button);menu.addAction('임시 저장',self.save);menu.addAction('임시 작성 불러오기',self.load);self.button.setMenu(menu)
    def store(self,*,create=False):return DraftStore(self.owner,self.role,create=create)
    def message(self,text):self.notify(text)
    def dirty(self):return self.capture()!=self.initial
    def can_save(self):
        source=str(self.source() or '')
        if source or self.current and self.current['source_ref']==source:return True
        return bool(self.has_content() if self.has_content is not None else normalized(self.capture())!=normalized(self.empty))
    def route(self,button,missing,*,signals=(),ready_enabled=lambda:True,ready_text='저장',can_draft=None):
        self.save_action=AutomaticSaveAction(button,self.widget,missing=missing,can_draft=can_draft or self.can_save,
            signals=signals,ready_enabled=ready_enabled,ready_text=ready_text)
        return self.save_action
    def defer_incomplete(self):
        if not self.save_action.missing():return False
        self.save();return True
    def refresh_action(self):
        if hasattr(self,'save_action'):self.save_action.refresh()
        self.on_refresh()
    def checked_basis(self):
        basis=self.basis()
        if basis!=self.original_basis():raise DraftError('원기록이 이 입력창을 연 뒤 변경됐습니다. 현재 입력은 유지합니다. 원기록을 다시 확인해 주세요.')
        return basis
    def save(self):
        try:
            value=self.capture()
            if not self.can_save():raise DraftError('입력을 시작한 뒤 임시 저장해 주세요. 기존 업무 자료는 그대로입니다.')
            source=str(self.source() or '')
            current=self.current if self.current and self.current['source_ref']==source else None
            # Preserve the form's original basis even if another window changed
            # the record. Draft save protects input; applying it still rechecks.
            basis=self.original_basis()
            if current and current['basis']!=basis:raise DraftError('원기록이 변경된 임시본입니다. 현재 입력과 보관본은 유지합니다.')
            with closing(self.store(create=True)) as s:
                self.current=s.save(self.kind,{'form_version':1,'values':value},basis=basis,source_ref=source,title=self.preview(value).split('\n')[0][:100],identifier=current['id'] if current else None,revision=current['revision'] if current else 0)
            self.initial=deepcopy(value);self.clean();self.refresh_action();self.message('임시 작성을 저장했습니다. 정상 업무 기록과 완료 상태는 바뀌지 않았습니다.')
        except Exception as exc:self.message(str(exc) if isinstance(exc,DraftError) else '입력 내용을 임시 보관하지 못했습니다. 입력은 유지합니다.')
    def choices(self):
        if not draft_path(self.owner,self.role).exists():return []
        with closing(self.store()) as s:return s.listing(self.kind,source_ref=str(self.source() or ''))
    def apply(self,row):
        with closing(self.store()) as s:
            latest=s.get(row['id'])
        if latest!=row:raise DraftError('임시본이 다른 창에서 변경됐습니다. 다시 불러와 확인해 주세요. 현재 입력은 유지합니다.')
        if row['kind']!=self.kind:raise DraftError('다른 입력창의 임시본은 적용하지 않습니다.')
        if row['state']!='draft':raise DraftError('이 임시본은 반영 도중 종료됐을 수 있습니다. 다시 저장하지 말고 원기록을 먼저 확인해 주세요.')
        if row['source_ref']!=str(self.source() or '') or row['basis']!=self.checked_basis():raise DraftError('기존 기록이나 연결이 변경됐습니다. 임시 입력은 보존했습니다. 현재 원기록을 먼저 확인해 주세요.')
        if row['needs_recheck']:
            from reference_ui import confirm
            if not confirm(self.widget,'보존한 임시 작성 확인','이 임시본은 복원한 백업에 포함된 당시 자료가 아닐 수 있습니다. 현재 자료와 비교한 뒤 이어 쓰시겠습니까?','이어 쓰기'):return False
        previous=deepcopy(self.capture());value=form_values(row)
        try:self.restore(deepcopy(value))
        except Exception:
            self.restore(previous);raise DraftError('임시 입력의 형식을 확인하지 못해 불러오지 않았습니다. 현재 입력과 보관본은 유지합니다.') from None
        self.current=row;self.initial=deepcopy(self.capture());self.clean();self.refresh_action();self.message('임시 작성을 불러왔습니다. 정상 저장·완료는 별도 조작입니다.');return True
    def load(self):
        try:
            rows=self.choices()
            if not rows:self.message('이 입력창에 보관한 임시 작성이 없습니다.');return
            if self.capture()!=self.initial:
                from reference_ui import confirm
                if not confirm(self.widget,'현재 입력 보호','현재 입력을 임시 저장하지 않고 보관본을 불러올까요?','불러오기'):return
            d=QDialog(self.widget);d.setWindowTitle('임시 작성 불러오기');layout=QVBoxLayout(d);listing=QListWidget();preview=QPlainTextEdit();preview.setReadOnly(True)
            for r in rows:listing.addItem((r['title'] or '작성 중인 입력')+' · '+r['updated_at']+(' · 반영 확인 필요' if r['state']=='pending' else ' · 복원 후 재확인' if r['needs_recheck'] else ''))
            def show_preview(i):
                try:preview.setPlainText(self.preview(form_values(rows[i])) if i>=0 else '')
                except (DraftError,KeyError,TypeError,ValueError):preview.setPlainText('임시 입력 형식을 확인할 수 없습니다. 보관본은 유지합니다.')
            listing.currentRowChanged.connect(show_preview)
            layout.addWidget(listing);layout.addWidget(preview,1);buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Open|QDialogButtonBox.StandardButton.Cancel)
            buttons.button(QDialogButtonBox.StandardButton.Open).setText('불러오기');buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('취소')
            buttons.accepted.connect(d.accept);buttons.rejected.connect(d.reject);layout.addWidget(buttons);apply_design(d)
            area=d.screen().availableGeometry();d.resize(min(760,area.width()-48),min(600,area.height()-48));listing.setCurrentRow(0)
            try:
                if d.exec()==QDialog.DialogCode.Accepted and listing.currentRow()>=0:self.apply(rows[listing.currentRow()])
            finally:d.deleteLater()
        except Exception as exc:self.message(str(exc) if isinstance(exc,DraftError) else '임시 작성을 불러오지 못했습니다. 현재 입력과 보관본은 유지합니다. 원기록을 확인해 주세요.')
    def begin(self,*,source_ref=None):
        self.applying=None
        if self.current is None:return True
        try:
            if source_ref is not None and self.current['source_ref']!=source_ref:return True
            if self.current['source_ref']!=str(self.source() or ''):self.current=None;return True
            self.preflight()
            basis=self.checked_basis()
            if self.current['basis']!=basis:raise DraftError('원기록이 바뀌었습니다. 입력을 보관하고 현재 기록을 다시 확인해 주세요.')
            with closing(self.store()) as s:
                self.current=s.save(self.kind,{'form_version':1,'values':self.capture()},basis=basis,source_ref=self.current['source_ref'],title=self.current['title'],identifier=self.current['id'],revision=self.current['revision'])
                self.current=s.transition(self.current['id'],self.current['revision'],'pending')
            self.applying=self.current
            return True
        except Exception as exc:
            from shipping_store import ShippingError
            from work_journal.store import JournalError
            from work_calendar.rules import CalendarError
            self.message(str(exc) if isinstance(exc,(DraftError,ShippingError,JournalError,CalendarError)) else '정상 저장 준비를 확인하지 못했습니다. 입력과 임시본은 유지합니다. 원기록을 확인한 뒤 다시 시도해 주세요.');return False
    def finished(self,result):
        if self.applying is None:return
        try:
            with closing(self.store()) as s:self.current=s.transition(self.applying['id'],self.applying['revision'],'applied',result_ref=str(result))
            self.current=None;self.initial=deepcopy(self.capture())
        except DraftError:
            text='정상 기록은 저장됐지만 임시본 반영 결과를 기록하지 못했습니다. 다시 저장하지 말고 원기록을 확인해 주세요.'
            self.message(text)
            # A dialog may close immediately after a successful business save;
            # keep this rare failure visible until explicitly acknowledged.
            from uni_ui.design import Prompt
            notice=Prompt(self.widget,'임시본 반영 결과 확인 필요',text,(('확인','close'),))
            try:notice.exec()
            finally:notice.deleteLater()
        finally:self.applying=None

def choose(control,value):
    index=control.findData(value)
    if index<0:control.addItem('임시 입력 · 연결 확인 필요',value);index=control.count()-1
    control.setCurrentIndex(index)


def missing_notice(widget,layout,session,*,source=None,index=None):
    from uni_ui.design import MissingFieldsNotice
    widget.missing_notice=MissingFieldsNotice(widget,source or session.save_action.missing,changed=session.save_action.changed)
    layout.insertWidget(layout.count()-1 if index is None else index,widget.missing_notice)

def attach_movement(d):
    from uni_data.kpp_movement.schema import validate_value
    def capture():return dict(fields=d.fields(),why=d.why.text())
    def restore(p):
        same_shape(p,capture())
        v=p['fields'];d.day.setDate(stored_date(v['day']))
        for key in ('kind','company','customer'):choose(getattr(d,key),v[key+'_id'] if key!='kind' else v[key])
        choose(d.place,v['place_id'])
        for key in ('pallet_kind','size','quantity'):getattr(d,key).setText(v[key])
        d.memo.setPlainText(v['memo']);d.why.setText(p['why'])
    def basis():return {'record':d.store.movements.get(d.record['id']) if d.record else None}
    session=DraftSession(d,d.store.path,'shipping','kpp',capture,restore,lambda:d.record['id'] if d.record else '',basis,d.notice.setText,lambda p:'KPP '+(p['fields']['quantity'] or '수량 미입력')+'장\n'+p['fields']['memo'],clean=lambda:setattr(d,'initial',deepcopy(d.value())),preflight=lambda:validate_value(d.fields()),original_basis=lambda:{'record':d.record})
    d.outer.itemAt(d.outer.count()-1).widget().layout().addWidget(session.button);d.draft_session=session
    from work_draft_routing import movement
    movement(d,session)
    missing_notice(d,d.outer,session)
    from work_action_boundary import install
    install(d,d.outer,'kpp')
    return session

def attach_journal(pane,kind,layout):
    def capture():
        if kind=='todo':return dict(text=pane.edit_text.text() if pane.editing else pane.new_text.text(),editing=pane.editing)
        return dict(text=pane.body.toPlainText(),day=pane.current_day)
    def source():return pane.selected if kind=='entry' or pane.editing else ''
    def relevant(row):
        return {k:row[k] for k in (('id','text','done') if kind=='todo' else ('id','day','text'))} if row else None
    def basis():
        key=source();rows=pane.store.todos() if kind=='todo' else pane.store.entries(pane.current_day)
        return {'record':relevant(next((r for r in rows if r['id']==key),None)) if key else None}
    def original_basis():return {'record':relevant(pane.rows.get(source())) if source() else None}
    def restore(p):
        same_shape(p,capture())
        if kind=='todo':
            if p['editing']:
                if pane.selected is None:raise DraftError('수정할 할 일을 먼저 선택해 주세요.')
                pane.editing=True;pane.edit_text.setText(p['text']);pane.position_editor()
            else:pane.new_text.setText(p['text'])
            pane.buttons()
        else:
            if pane.selected is not None and p['day']!=pane.current_day:raise DraftError('기존 업무일지의 날짜는 임의로 바꾸지 않습니다.')
            if pane.selected is None:
                with QSignalBlocker(pane.day):pane.day.setDate(stored_date(p['day']))
                pane.current_day=p['day'];pane.rows={r['id']:r for r in pane.store.entries(p['day'])};pane.fill()
            pane.body.setPlainText(p['text']);pane.buttons()
    def preflight():
        from work_journal.store import content,day_value
        content(capture()['text'])
        if kind=='entry':day_value(pane.current_day)
    def clean():
        if kind=='entry':pane.buttons() # A working copy is still not the posted journal body.
    session=DraftSession(pane,pane.store.path,'journal',kind,capture,restore,source,basis,pane.status.setText,lambda p:('할 일' if kind=='todo' else p['day'])+' · '+(p['text'].split('\n')[0][:80] or '내용 미입력')+'\n'+p['text'],clean=clean,preflight=preflight,original_basis=original_basis)
    if kind=='todo':
        def describe_scope():
            scope='수정 중인 할 일' if pane.editing else '새 할 일'
            actions=session.button.menu().actions()
            actions[0].setText(scope+' 임시 저장');actions[1].setText(scope+' 임시 작성 불러오기')
        session.button.menu().aboutToShow.connect(describe_scope)
    layout.addWidget(session.button);pane.draft_session=session
    from work_draft_routing import journal
    journal(pane,session,kind)
    if kind=='todo':
        from work_draft_routing import present
        missing_notice(pane,pane.layout(),session,source=lambda:[] if present(pane.edit_text.text() if pane.editing else pane.new_text.text()) else ['할 일'])
        pane.new_text.textChanged.connect(pane.missing_notice.refresh)
    else:missing_notice(pane,pane.editor.layout(),session)
    from work_action_boundary import install
    install(pane,pane.layout() if kind=='todo' else pane.list_panel.layout(),kind,index=1)
    return session

def attach_shipment(d,buttons):
    from dataclasses import asdict
    from shipping_store import Item,Task,validate
    def dates():
        result={}
        for key in ('request_date','loading','unloading','visit_date','visit_start','visit_end'):
            c=getattr(d,key);r={'known':c.known.isChecked()}
            if hasattr(c,'day'):r['day']=c.day.date().toString('yyyy-MM-dd')
            if hasattr(c,'time'):r['time']=c.time.time().toString('HH:mm')
            if getattr(c,'time_known',None) is not None:r['time_known']=c.time_known.isChecked()
            result[key]=r
        return result
    def capture():return dict(record=asdict(d.value()),dates=dates())
    def restore(p):
        same_shape({k:v for k,v in p.items() if k!='record'},{'dates':dates()})
        r=p['record']
        from dataclasses import fields
        from shipping_store import Shipment
        if set(r)!={f.name for f in fields(Shipment)}:raise DraftError('출고 임시 입력 구성을 확인하지 못했습니다.')
        for key in d.inputs:
            if not isinstance(r[key],str):raise DraftError('출고 입력 내용을 확인하지 못했습니다.')
        for item in r['items']:same_shape(item,asdict(Item()))
        for task in r['tasks']:same_shape(task,asdict(Task('')))
        for key,control in d.inputs.items():control.setText(r[key])
        for name,key in [('shipping_company','shipping_company'),('dispatch_method','dispatch_method'),('transport','transport'),('status','status'),('shipment_type','shipment_type')]:choose(getattr(d,name),r[key])
        d.urgent.setChecked(r['urgent']);d.cancel_reason.setText(r['cancel_reason']);d.special.setPlainText(r['special']);d.memo.setPlainText(r['memo'])
        d.reference_value=deepcopy(r['reference']);d.reference_contact.setText((r['reference'] or {}).get('contact',''));d.reference_phone.setText((r['reference'] or {}).get('phone',''))
        for key,v in p['dates'].items():
            c=getattr(d,key)
            if 'day'in v:c.day.setDate(stored_date(v['day']))
            if 'time'in v:c.time.setTime(stored_time(v['time']))
            c.known.setChecked(v['known'])
            if 'time_known'in v:c.time_known.setChecked(v['time_known'])
        with QSignalBlocker(d.items):
            d.items.setRowCount(0)
            for item in r['items']:d.add_item(Item(**item))
        panel=d.calculation_panel;panel.lines={};panel.active=r['calculation'] is not None;panel.plan=deepcopy((r['calculation'] or {}).get('plan'))
        from uni_data import shipment_calculation as calc
        for i,item in enumerate(r['items']):
            line=deepcopy(r['calculation']['lines'][i]) if r['calculation'] else calc.new_line(item)
            panel.lines[line['key']]=line;panel.set_key(i,line['key'])
        with QSignalBlocker(d.tasks):
            d.tasks.setRowCount(0)
            for task in r['tasks']:d.add_task(Task(**task))
        panel.refresh();d.update_visit_fields()
    def basis():return {'record':asdict(d.store.get(d.record.id)) if d.record.version else None}
    def preflight():validate(d.value(),allow_unknown_customer=not d.customer_required,require_company=not d.record.version,companies=d.store.company_choices())
    session=DraftSession(d,d.store.path,'shipping','shipment',capture,restore,lambda:d.record.id if d.record.version else '',basis,d.error.setText,
        lambda p:(p['record']['customer'] or '거래처 미입력 출고')+'\n'+p['record']['memo']+'\n'+'\n'.join(i['name']+' '+i['quantity']+' '+i['unit'] for i in p['record']['items']),clean=lambda:setattr(d,'initial',asdict(d.value())),preflight=preflight,original_basis=lambda:{'record':asdict(d.record) if d.record.version else None})
    buttons.addButton(session.button,QDialogButtonBox.ButtonRole.ActionRole);d.draft_session=session
    from work_draft_routing import shipment
    shipment(d,session)
    missing_notice(d,d.layout(),session)
    from work_action_boundary import install
    install(d,d.layout(),'shipment')
    return session

def attach_calendar(d,buttons):
    from dataclasses import asdict
    def restore(p):
        same_shape(p,{'event':asdict(d.value())})
        e=p['event'];d.title.setText(e['title']);d.date.setDate(stored_date(e['anchor']));choose(d.kind,e['kind']);d.weekday.setCurrentIndex(e['weekday']);d.details.setPlainText(e['details']);d.colors.buttons[e['color_key']].click()
    def basis():
        if not d.item:return {'record':None}
        item=next((x for x in d.store.occurrences(d.item.date,d.item.date) if x.series==d.item.series),None)
        return {'record':asdict(item) if item else None}
    session=DraftSession(d,d.store.path,'calendar','event',lambda:{'event':asdict(d.value())},restore,lambda:str(d.item.series)+':'+d.item.date if d.item else '',basis,d.status.setText,lambda p:p['event']['title'] or '일정명 미입력',clean=lambda:setattr(d,'original',asdict(d.value())),preflight=lambda:d.value().validate(),original_basis=lambda:{'record':asdict(d.item) if d.item else None})
    buttons.addButton(session.button,QDialogButtonBox.ButtonRole.ActionRole);d.draft_session=session
    from work_draft_routing import calendar
    calendar(d,session)
    missing_notice(d,d.layout(),session)
    from work_action_boundary import install
    install(d,d.layout(),'event')
    return session

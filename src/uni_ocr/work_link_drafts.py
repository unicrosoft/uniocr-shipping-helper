"""Preserve unlinked place/price input outside normal reference tables."""
from copy import deepcopy
from PySide6.QtWidgets import QComboBox
from uni_data.drafts import DraftError
from shipping_store import ShippingError
from work_drafts import DraftSession,same_shape,choose


class LinkDrafts:
    def __init__(self,dialog,kind):
        self.d=dialog;self.kind=kind;self.links=('customer_id',) if kind=='place_form' else ('customer_id','product_id')
        self.original_text=dialog.save_button.text()
        from ui_layout import ElidingLabel
        self.hint=ElidingLabel();self.hint.setStyleSheet('color:#9A5700;font-size:16px;')
        dialog.layout().insertWidget(dialog.layout().count()-1,self.hint)
        session=self.session=DraftSession(dialog,dialog.owner.path,'shipping',kind,self.capture,self.restore,
            lambda:dialog.record['id'] if dialog.record else '',self.basis,dialog.notice.setText,self.preview,
            clean=lambda:setattr(dialog,'initial',deepcopy(dialog.value())),preflight=self.preflight,
            original_basis=lambda:{'record':dialog.record},on_refresh=self.refresh)
        session.has_content=lambda:any(v.strip() for k,v in self.capture()['fields'].items() if k!='tax')
        dialog.draft_session=session
        dialog.layout().itemAt(dialog.layout().count()-1).widget().layout().addWidget(session.button)
        for key,c in dialog.inputs.items():
            (c.currentIndexChanged if isinstance(c,QComboBox) else c.textChanged).connect(self.refresh)
            if kind=='price_form' and key in self.links:
                c.activated.connect(lambda _,key=key:self.confirm_selection(key))
        dialog.active.toggled.connect(self.refresh);dialog.auto_save_state.changed.connect(self.refresh)
        self.refresh()

    def capture(self):
        fields,_,active=self.d.value()
        revisions={key:self.d.selected_revisions.get((key,fields[key]),0) for key in self.links} if self.kind=='price_form' else {}
        return dict(fields=fields,active=active,selections=revisions)

    def basis(self):
        repo=self.d.owner.references if self.kind=='place_form' else self.d.owner.catalog
        category='places' if self.kind=='place_form' else 'prices'
        return {'record':repo.get(category,self.d.record['id']) if self.d.record else None}

    def restore(self,p):
        same_shape(p,self.capture())
        if any(type(v) is not int or v<0 for v in p['selections'].values()):raise DraftError('연결 선택의 확인 정보를 읽지 못했습니다. 보관본은 유지합니다.')
        if self.kind=='place_form' and self.d.record and p['fields']['customer_id']!=self.d.record['customer_id']:
            raise DraftError('기존 납품 장소를 다른 거래처로 옮기지 않습니다. 보관본은 유지합니다.')
        for key,c in self.d.inputs.items():
            if isinstance(c,QComboBox):choose(c,p['fields'][key])
            else:c.setText(p['fields'][key])
        self.d.active.setChecked(p['active'])
        if self.kind=='price_form':
            for key,revision in p['selections'].items():self.d.selected_revisions[(key,p['fields'][key])]=revision
        self.refresh()

    def parent_missing(self):return any(not self.d.inputs[key].currentData() for key in self.links)

    def refresh(self,*_):
        missing=self.parent_missing();button=self.d.save_button
        button.setText('임시 저장' if missing else self.original_text)
        button.setEnabled(self.session.can_save() if missing else True)
        text='연결 전 임시 보관 · 정상 자료에는 미등록' if missing else ''
        if self.kind=='price_form' and not missing:
            fields=self.capture()['fields']
            for key in self.links:
                try:
                    row=self.parent_record(key,fields[key])
                    if row['revision']!=self.d.selected_revisions.get((key,fields[key])) or not row['active'] or row['state']!='ready':
                        text='연결 자료 변경 · 목록에서 현재 거래처/제품을 직접 다시 선택해 주세요.'
                except ShippingError:text='연결 확인 필요 · 현재 거래처/제품을 직접 선택해 주세요.'
        self.hint.setText(text);self.hint.setVisible(bool(text));self.hint.setAccessibleDescription(text)
        button.setToolTip(text or ('기존 임시 자료로 저장합니다. 입력 형식과 연결은 저장할 때 검증합니다.' if self.d.state.currentData()=='draft' else '정식 저장 후보입니다. 저장할 때 기존 검증을 거칩니다.'))

    def parent_record(self,key,value):
        return (self.d.owner.references.get('customers',value) if key=='customer_id' else self.d.owner.catalog.get('products',value))

    def confirm_selection(self,key):
        value=self.d.inputs[key].currentData()
        if not value:self.refresh();return
        try:
            record=self.parent_record(key,value)
            if record['state']!='ready' or not record['active']:raise ShippingError('정식 저장·사용 중인 거래처와 제품을 직접 선택해 주세요.')
            self.d.selected_revisions[(key,value)]=record['revision']
        except ShippingError as exc:self.d.notice.setText(str(exc))
        self.refresh()

    def preflight(self):
        fields,state,_=self.d.value()
        if self.kind=='price_form':
            from uni_data.catalog_data import check_values
            check_values('prices',fields,state)
            for key in self.links:
                record=self.parent_record(key,fields[key])
                if record['state']!='ready' or not record['active'] or record['revision']!=self.d.selected_revisions.get((key,fields[key])):
                    raise ShippingError('연결 자료가 변경됐습니다. 현재 거래처/제품을 목록에서 직접 다시 선택해 주세요.')
        else:self.d.owner.references.get('customers',fields['customer_id'])

    def save_instead(self):
        if not self.parent_missing():return False
        self.session.save();return True

    def preview(self,p):
        if self.kind=='place_form':return '납품 장소 · '+(p['fields']['name'] or p['fields']['address'] or p['fields']['memo'] or '연결 전 입력')+'\n'+p['fields']['memo']
        return '현재 단가 · '+(p['fields']['amount']+'원' if p['fields']['amount'] else '금액 미입력')+'\n'+p['fields']['note']


def attach(dialog,kind):
    dialog.link_drafts=LinkDrafts(dialog,kind)

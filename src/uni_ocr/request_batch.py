"""Keep a failed automatic row batch in memory for retry or cancellation."""
from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QListWidget
from shipping_ui import plain_label,button
from shipping_store import ShippingError


class BatchRetry(QDialog):
    def __init__(self,owner,packet,registrations,error):
        super().__init__(owner)
        from request_review import EvidencePane
        self.setWindowTitle('표 출고 접수 · 다시 저장')
        self.setMinimumSize(640,440)
        area=self.screen().availableGeometry();self.resize(min(900,area.width()-24),min(650,area.height()-48))
        self.saved=();self.registrations=registrations;self.store=owner.store;self.packet=packet;self.owner=owner
        layout=QVBoxLayout(self)
        layout.addWidget(plain_label((f'표의 출고 {len(registrations)}건을 저장하지 못했습니다.' if registrations else '요청서의 출고 행을 분류하지 못했습니다.')+' 일부만 등록하지 않았으며 인식한 원본은 이 창에 유지됩니다.'))
        self.error=plain_label(error);layout.addWidget(self.error)
        self.evidence=EvidencePane(packet,owner,self);layout.addWidget(self.evidence,1)
        rows=QListWidget();rows.setMaximumHeight(100)
        for i,(record,evidence) in enumerate(registrations,1):
            rows.addItem(f'{i}행 · '+(record.loading_date or '상차일 미확인')+' · '+
                ' / '.join(item.name+' '+item.quantity+item.unit for item in record.items))
        layout.addWidget(rows)
        actions=QHBoxLayout();actions.addStretch()
        self.save_button=button('전체 접수 다시 저장',self.save);actions.addWidget(self.save_button)
        actions.addWidget(button('취소',self.reject));layout.addLayout(actions)

    def save(self):
        self.save_button.setEnabled(False)
        try:
            if not self.registrations:
                from request_split import classify_many,registration_evidence
                drafts=classify_many(self.packet,self.store.dictionary_entries())
                registrations=tuple((d.record,registration_evidence(self.packet,d)) for d in drafts)
                companies=self.owner.choose_companies(tuple(d.record for d in drafts))
                if companies is None:self.save_button.setEnabled(True);return
                for draft,company in zip(drafts,companies):draft.record.shipping_company=company
                self.registrations=registrations
            if len(self.registrations)==1:self.saved=(self.store.register_request(*self.registrations[0],automatic=True),)
            else:self.saved=self.store.register_requests(self.registrations,automatic=True)
        except (ShippingError,MemoryError,ValueError,TypeError) as exc:
            self.error.setText(str(exc) if isinstance(exc,ShippingError) else '접수 저장에 실패했습니다. 기존 자료는 유지됩니다.')
            self.save_button.setEnabled(True);return
        self.accept()

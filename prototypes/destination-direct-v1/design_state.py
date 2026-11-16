"""Memory-only proposal. No store, OCR engine, clipboard or shipment status access."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Origin:
    source_id: str
    page: int
    version: str
    word_indices: tuple
    polygons: tuple
    text: str
    page_fingerprint: str
    location: str


@dataclass(frozen=True)
class Intent:
    context: str
    revision: int
    members: tuple
    before: str
    after: str
    origin: Origin


class DesignState:
    def __init__(self,existing='',grouped=False,conflicting=False):
        self.context='review-a';self.revision=0
        self.members=('표1행 · 6.5 합성컵A / 648박스','표2행 · 190g 합성컵B / 216박스') if grouped else ('현재 출고 · 품목1행',)
        self.grouped=grouped;self.conflicting=conflicting
        self.row_candidates=('QA-품목1 후보','QA-품목2 다른 후보') if conflicting else ()
        self.initial_value=existing;self.field_value=existing
        self.other_value='QA-다른 출고의 기존 하차지'
        self.selection=None;self.candidate_origin=None;self.candidate='';self.candidate_edited=False
        self.page_available=True;self.page_fingerprint='';self.stale=False
        self.source_id='synthetic-request'
        self.pending_assignments=[];self.dirty=False
        self.dispatch_state='pending';self.close_state='pending'

    def select(self,origin):
        self.selection=origin
        if origin is None:
            self.stale=bool(self.candidate_origin);return
        if not self.candidate_edited:
            self.candidate_origin=origin;self.candidate=origin.text;self.stale=False
        else:self.stale=origin!=self.candidate_origin

    def edit_candidate(self,text):
        self.candidate=text
        self.candidate_edited=bool(self.candidate_origin and text!=self.candidate_origin.text)
        self.dirty=True

    def refresh_candidate(self):
        if self.selection is None:raise ValueError('원문 단어나 문구를 먼저 선택하세요.')
        self.candidate_origin=self.selection;self.candidate=self.selection.text;self.candidate_edited=False;self.stale=False

    def cancel_selection(self):
        self.selection=None;self.candidate_origin=None;self.candidate='';self.candidate_edited=False;self.stale=False
        self.dirty=bool(self.pending_assignments or self.field_value!=self.initial_value)

    def reason(self):
        if not self.page_available:return '원본 페이지 이미지를 표시하지 못했습니다. 기존 입력은 유지합니다.'
        if self.selection is None or self.candidate_origin is None:return '원본 위 단어를 클릭하거나 문구를 드래그해 선택하세요.'
        if self.stale:return '새 선택과 수정 중인 후보의 근거가 다릅니다. 후보 갱신 또는 선택 취소를 해 주세요.'
        origin=self.candidate_origin
        if origin.source_id!=self.source_id or not origin.word_indices or len(origin.word_indices)!=len(origin.polygons) or any(type(i) is not int or i<0 for i in origin.word_indices):return '현재 원본의 단어 선택 근거를 확인하지 못했습니다. 다시 선택하세요.'
        if self.candidate_origin.page_fingerprint!=self.page_fingerprint:return '원문 페이지 또는 OCR 버전이 달라졌습니다. 현재 원문에서 다시 선택하세요.'
        if not self.candidate.strip():return '하차지 입력 후보가 비어 있습니다.'
        return ''

    def prepare(self):
        if reason:=self.reason():raise ValueError(reason)
        return Intent(self.context,self.revision,self.members,self.field_value,self.candidate,self.candidate_origin)

    def needs_confirmation(self,intent):
        return self.conflicting or bool(intent.before and intent.before!=intent.after)

    def apply(self,intent,confirmed=False):
        current=self.prepare()
        if current!=intent:raise ValueError('확인 중 대상이나 입력이 바뀌었습니다. 현재 출고를 다시 확인하세요.')
        if self.needs_confirmation(intent) and not confirmed:raise ValueError('기존 값 또는 행별 후보의 변경 확인이 필요합니다.')
        self.field_value=intent.after
        self.pending_assignments.append({'field':'unloading_place','method':'manual_selection',
            'source_id':intent.origin.source_id,'page':intent.origin.page,'version':intent.origin.version,
            'word_indices':intent.origin.word_indices,'text':intent.origin.text,
            'before':intent.before,'applied_value':intent.after,
            'context':intent.context,'members':intent.members})
        self.dirty=True

    def change_context(self,context,members,existing='',discard=False):
        if self.dirty and not discard:return False
        self.context=context;self.members=tuple(members);self.revision+=1
        self.initial_value=existing;self.field_value=existing;self.pending_assignments=[];self.cancel_selection();self.dirty=False
        return True

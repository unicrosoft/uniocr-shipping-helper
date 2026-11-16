"""Synthetic, memory-only review proposal. No production modules or persistence."""
from dataclasses import dataclass
from datetime import date
import re

RAW_RANGE = '11/17(화)~11/18(수)'
RAW_ORDER = '11/12'
RAW_SPECIAL = '※ 합성 바코드 구분 확인\n* QA-파레트 전표처리'
RAW_HAND = '합성 추가컵 5박스 (부가 기재 판독 확인 필요)'


@dataclass(frozen=True)
class PrintedRow:
    key: str
    name: str
    specification: str
    boxes: int
    pallets: int
    destination: str = 'QA-하차처-가상지점'
    date_range: str = RAW_RANGE
    vehicle: str = '5톤 용차'
    pallet_kind: str = 'QA-파레트'
    original_name: str = ''


@dataclass(frozen=True)
class HandItem:
    name: str
    boxes: int
    note: str
    source: str = '수기 문구 · 원문 하단'
    raw: str = RAW_HAND


@dataclass(frozen=True)
class ActualPallets:
    quantity: int
    evidence: str
    kind: str = 'QA-파레트'


def positive_integer(value):
    if not isinstance(value, str) or not re.fullmatch(r'[1-9][0-9]*', value.strip()):
        return None
    # Prototype guard against pathological input, not a new shipment quantity policy.
    return int(value) if len(value.strip()) <= 12 else None


class Review:
    def __init__(self, destination='QA-하차처-가상지점', rows=None, actual=None):
        self.rows = tuple(rows or (
            PrintedRow('row-a', '6.5 합성컵A', '160g', 648, 9, destination,original_name='6.5 합성컵A(160g)'),
            PrintedRow('row-b', '합성컵B', '190g', 216, 3, destination,original_name='190g 합성컵B'),
        ))
        self.selected = [r.key for r in self.rows]
        self.group_confirmed = False
        self.destination_input = destination
        self.linked_destination = None
        self.pallet_input = str(self.printed_pallets)
        self.approved_pallets = None
        self.actual = actual
        self.hand_name, self.hand_boxes, self.hand_note = '합성 추가컵', '5', ''
        self.hand_checked = False
        self.hand = None
        self.schedule_input = {k: '' for k in ('loading_date','loading_time','unloading_date','unloading_time')}
        self.approved_schedule = None
        self.dirty = False
        # Sentinels model pre-existing protected data, not real records.
        self.dispatch_state = 'pending'
        self.receipt_state = 'pending'
        self.pallet_close_state = 'pending'
        self.existing_manual = 'QA-기존 제이엘 수기 수정본 보존'
        self.existing_history = (('QA-이전 완료', '2034-01-01T09:00:00'),)

    @property
    def chosen(self): return tuple(r for r in self.rows if r.key in self.selected)
    @property
    def printed_boxes(self): return sum(r.boxes for r in self.chosen)
    @property
    def printed_pallets(self): return sum(r.pallets for r in self.chosen)
    @property
    def total_boxes(self): return self.printed_boxes + (self.hand.boxes if self.hand else 0)

    def conflicts(self):
        result = []
        for field, caption in (('destination','하차지'),('date_range','출고일 조건'),('vehicle','차량 조건'),('pallet_kind','파레트 종류')):
            values = {getattr(r,field).strip() for r in self.chosen if getattr(r,field).strip()}
            if len(values)>1: result.append(caption+'가 행마다 다릅니다. 하나로 묶기 전에 따로 검수하세요.')
        return result

    def select(self, key, selected):
        if key not in {r.key for r in self.rows}: raise ValueError('알 수 없는 원문 행입니다.')
        before = tuple(self.selected)
        self.selected = [r.key for r in self.rows if (r.key==key and selected) or (r.key!=key and r.key in self.selected)]
        if tuple(self.selected)!=before:
            self.group_confirmed=False; self.linked_destination=None
            self.approved_pallets=None; self.approved_schedule=None
            # Preserve typed corrections. The source sum always remains separate.
            self.hand_checked=False; self.hand=None; self.dirty=True

    def confirm_group(self):
        if not self.chosen: raise ValueError('묶을 품목 행을 선택하세요.')
        if self.conflicts(): raise ValueError('\n'.join(self.conflicts()))
        self.group_confirmed = not self.group_confirmed; self.dirty=True

    def edit_destination(self, value):
        if value!=self.destination_input:
            self.destination_input=value; self.linked_destination=None; self.dirty=True

    def link_destination(self):
        if not self.chosen or not self.destination_input.strip(): raise ValueError('선택 행과 하차지 문구를 확인하세요.')
        self.linked_destination=self.destination_input.strip(); self.dirty=True

    def edit_pallets(self,value): self.pallet_input=value; self.dirty=True
    def approve_pallets(self):
        value=positive_integer(self.pallet_input)
        if not self.chosen or self.conflicts() or value is None:
            raise ValueError('선택 행의 조건과 양의 정수 요청 수량을 확인하세요.')
        self.approved_pallets = None if self.approved_pallets==value else value
        self.dirty=True

    def edit_hand(self, name, boxes, note):
        current=(self.hand_name,self.hand_boxes,self.hand_note)
        if current!=(name,boxes,note):
            self.hand_name,self.hand_boxes,self.hand_note=name,boxes,note
            self.hand_checked=False; self.dirty=True

    def hand_reason(self):
        if not self.chosen: return '먼저 이 배차에 포함할 인쇄 품목을 선택하세요.'
        if self.conflicts(): return '행별 하차지·일정·차량 조건의 차이를 먼저 확인하세요.'
        if not self.hand_name.strip() or positive_integer(self.hand_boxes) is None:
            return '품목명과 확인한 박스 수를 입력하세요.'
        if not self.hand_checked: return '원문 판독과 동일 배차 포함 여부를 직접 확인하면 추가할 수 있습니다.'
        return ''

    def apply_hand(self):
        if reason:=self.hand_reason(): raise ValueError(reason)
        self.hand=HandItem(self.hand_name.strip(),positive_integer(self.hand_boxes),self.hand_note)
        self.dirty=True

    def remove_hand(self):
        self.hand=None; self.hand_checked=False; self.dirty=True

    def cancel_hand_edit(self):
        if self.hand:
            self.hand_name,self.hand_boxes,self.hand_note=self.hand.name,str(self.hand.boxes),self.hand.note
            self.hand_checked=True

    def schedule_reason(self):
        values=self.schedule_input
        if not values['loading_date'] and not values['unloading_date']: return '직접 확인한 상차일 또는 하차일을 입력하세요.'
        for prefix in ('loading','unloading'):
            day,clock=values[prefix+'_date'].strip(),values[prefix+'_time'].strip()
            if day:
                try:
                    if date.fromisoformat(day).isoformat()!=day: raise ValueError()
                except ValueError:return '날짜는 연도를 포함한 YYYY-MM-DD로 확인하세요.'
            if clock and (not day or not re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',clock)):
                return '시각을 넣을 때는 해당 날짜와 HH:mm 표현을 확인하세요.'
        return ''

    def approve_schedule(self):
        if self.approved_schedule==self.schedule_input:
            self.approved_schedule=None
        else:
            if reason:=self.schedule_reason():raise ValueError(reason)
            self.approved_schedule=dict(self.schedule_input)
        self.dirty=True

    def request_example(self):
        lines=['[검수용 예시 · 복사/접수 미연결]',
               '묶음 : '+('1건 확인' if self.group_confirmed else '확인 필요'),
               '하차지 : '+(self.linked_destination or '후보 연결 확인 필요'),
               '상세 주소 : 확인 필요', '상차지 : 확인 필요']
        if self.group_confirmed and self.approved_pallets is not None:
            lines.append(f'파레트 : AJ {self.approved_pallets}p')
        else:lines.append('파레트 : 요청서 기재 QA-파레트 '+str(self.printed_pallets)+'판 / 요청용 승인 전')
        lines += [f'박스 수 : {self.total_boxes}box', '차량 : '+(' / '.join(dict.fromkeys(r.vehicle for r in self.chosen)) or '확인 필요'), '물품 :']
        lines += [f'  {r.name} / {r.specification} / {r.boxes}박스 [원문 표]' for r in self.chosen]
        if self.hand:lines.append(f'  {self.hand.name} / {self.hand.boxes}박스 [사용자 확인 수기 추가]')
        if self.approved_schedule:
            for prefix,caption in (('loading','상차 예정'),('unloading','하차 예정')):
                day=self.approved_schedule[prefix+'_date'];clock=self.approved_schedule[prefix+'_time']
                if day:lines.append(caption+' : '+day+(' '+clock if clock else ' / 시각 미정'))
        if not self.approved_schedule or not self.approved_schedule['loading_date']:
            lines.append('상차 예정 : 확인 필요')
        if not self.approved_schedule or not self.approved_schedule['unloading_date']:
            lines.append('하차 예정 : 확인 필요')
        lines += ['출고일 원문 : '+RAW_RANGE, '특이사항 :',RAW_SPECIAL,
                  '미확인 : 회사·거래처·상세 상차지·연락처·운임/결제 등 기존 제이엘 검수에서 확인']
        return '\n'.join(lines)

    def warnings(self):
        values=self.conflicts()
        if not self.chosen:values.append('묶을 원문 행 없음')
        if not self.group_confirmed:values.append('배차 묶음 확인 필요')
        if not self.linked_destination:values.append('공통 장소의 하차지 연결 필요')
        values.append('하차지 상세 주소 확인 필요')
        if not self.approved_schedule:values.append('출고일 범위 의미·연도·일정 확인 필요')
        elif self.approved_schedule!=self.schedule_input:values.append('일정 수정 입력 미적용')
        if self.approved_pallets is None:values.append('요청용 파레트 수량 승인 필요')
        elif positive_integer(self.pallet_input)!=self.approved_pallets:values.append('파레트 입력 변경 미적용')
        if self.hand is None:values.append('수기 후보 미확정 · 합계 제외')
        elif (self.hand_name.strip(),self.hand_boxes,self.hand_note)!=(self.hand.name,str(self.hand.boxes),self.hand.note):values.append('수기 수정 입력 미적용')
        if self.actual and self.actual.quantity!=self.printed_pallets:
            values.append(f'요청서 {self.printed_pallets}판 / 실제 {self.actual.quantity}판 차이 확인 필요')
        return tuple(dict.fromkeys(values))

"""Six-screen reference UI building blocks; values come only from caller ports."""
from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QTableWidgetItem
from uni_ui.design import label, button, line_edit, multiline_edit, panel, row, table

EMPTY = '조회된 내용이 없습니다.'


def populate(view, rows, numeric=()):
    view.setRowCount(len(rows))
    for r, values in enumerate(rows):
        for c, value in enumerate(values):
            item = QTableWidgetItem(value); item.setToolTip(value)
            item.setTextAlignment(Qt.AlignmentFlag.AlignVCenter | (Qt.AlignmentFlag.AlignRight if c in numeric else Qt.AlignmentFlag.AlignLeft))
            view.setItem(r,c,item)


class ReferenceList(QWidget):
    edit_requested = Signal(str)
    demo_requested = Signal(str,str)

    def __init__(self, category, ports, parent=None):
        super().__init__(parent)
        self.category = category; self.ports = ports; self.selected = None
        self.source = (); self.indices = []
        layout = QVBoxLayout(self); layout.setContentsMargins(0,0,0,0); layout.setSpacing(24)
        headings = {'customers':'거래처 · 장소','products':'제품 · 라벨','prices':'거래처별 단가','companies':'우리 업체'}
        layout.addWidget(label(headings[category],'section'))
        self.query = line_edit(placeholder='거래처명 · 담당자 · 주소 검색' if category == 'customers' else '제품명 · 규격 검색' if category == 'products' else '품목명 · 규격 검색')
        self.customer_filter = QComboBox(); self.customer_filter.setMinimumHeight(48)
        if category in ('customers','products'):
            kind = '거래처 등록' if category == 'customers' else '제품 등록'
            layout.addWidget(row(self.query,button(kind,lambda:self.edit_requested.emit(kind),primary=True,icon_name='plus')))
        elif category == 'prices':
            layout.addWidget(row(self.customer_filter,self.query,button('단가 입력 시연',lambda:self.demo_requested.emit('거래처 단가 입력','거래처 기본 단가와 이번 출고의 적용 단가는 구분합니다. 새 가격·금액은 추정하지 않습니다.'))))
        headers = {'customers':('거래처','저장 구분','담당자'), 'products':('제품명','규격','박스당 수량'),
                   'prices':('거래처','품목명','규격','박스당 단가','적용 정보'), 'companies':('업체','표시 이름')}
        self.numeric = (2,) if category == 'products' else (3,) if category == 'prices' else ()
        self.table = table(headers[category], [], numeric_columns=self.numeric)
        self.empty = label(EMPTY,'muted'); self.empty.hide()
        self.detail = multiline_edit(read_only=True); self.detail.setMinimumSize(0,0)
        self.product_title = label('','section'); self.label_types = QComboBox()
        self.label_types.addItems(('속라벨','박스 라벨')); self.label_types.setMinimumHeight(48)
        self.actions = []
        if category == 'prices':
            layout.addWidget(self.table,1); layout.addWidget(self.empty)
            layout.addWidget(label('부가세 별도 · 기존 기록 출처와 적용 범위를 확인합니다. 단가·금액을 자동 확정하지 않습니다.','muted'))
        else:
            body = QWidget(); split = QHBoxLayout(body)
            split.setContentsMargins(0,0,0,0); split.setSpacing(24)
            listing, left = panel({'customers':'거래처 목록','products':'제품 목록','companies':'업체 목록'}[category])
            left.addWidget(self.table,1); left.addWidget(self.empty)
            details, right = panel({'customers':'거래처 · 납품 장소 상세','products':'선택 제품의 라벨 정보','companies':'선택 업체 정보'}[category])
            if category == 'products':
                right.addWidget(self.product_title)
                right.addWidget(row(label('라벨 종류','muted'),self.label_types))
            right.addWidget(self.detail,1)
            if category == 'customers':
                edit = button('거래처 수정',lambda:self.edit_requested.emit('거래처 수정'),icon_name='pencil')
                place = button('장소 추가',lambda:self.edit_requested.emit('장소 등록'),icon_name='plus')
                right.addWidget(row(edit,place)); self.actions = [edit,place]
                right.addWidget(button('변경 이력',lambda:self.demo_requested.emit('거래처 변경 이력','합성 주소 수정 예시\n기준정보의 실제 연결·저장 정책은 이번 시안에서 바뀌지 않습니다.'),icon_name='history'))
            elif category == 'products':
                edit = button('제품 · 라벨 수정',lambda:self.edit_requested.emit('제품 수정'),icon_name='pencil')
                right.addWidget(row(edit,button('라벨 계산 예시',lambda:self.demo_requested.emit('라벨 계산 예시','합성 고정 결과: 속라벨 20개 / 용지 2장\n실제 계산기는 연결하지 않았습니다.')))); self.actions = [edit]
            else:
                right.addWidget(button('업체 정보 수정 시연',lambda:self.demo_requested.emit('업체 정보 수정','회사명·문서 표기·연락처 입력을 그룹으로 분리하는 배치입니다. 실제 설정은 변경하지 않습니다.')))
            split.addWidget(listing,9 if category == 'companies' else 11)
            split.addWidget(details,11 if category == 'companies' else 9); layout.addWidget(body,1)
        self.table.currentCellChanged.connect(self._selected)
        self.query.textChanged.connect(self.filter)
        self.customer_filter.currentIndexChanged.connect(self.filter)
        self.label_types.currentTextChanged.connect(self.render_detail)
        self.reload()

    def reload(self):
        self.source = self.ports.rows(self.category)
        if self.category == 'prices' and not self.customer_filter.count():
            self.customer_filter.addItems(['전체 거래처',*dict.fromkeys(r[0] for r in self.source)])
        self.filter()

    def filter(self, *_):
        query = self.query.text().strip()
        if self.category == 'prices':
            self.indices = [i for i,r in enumerate(self.source) if (self.customer_filter.currentIndex() <= 0 or self.customer_filter.currentText() == r[0]) and query in r[1]]
        else:
            self.indices = [i for i,r in enumerate(self.source) if query in ' '.join(r)]
        rows = [self.source[i] for i in self.indices]
        display = [(r[0],r[2],r[3]) for r in rows] if self.category == 'customers' else [r[:3] for r in rows] if self.category == 'products' else rows
        self.table.blockSignals(True)
        try:
            populate(self.table,display,self.numeric)
            self.table.setCurrentCell(-1,-1)
        finally:self.table.blockSignals(False)
        self.selected = None; self.empty.setVisible(not rows)
        if rows:self.table.setCurrentCell(0,0); self.table.selectRow(0)
        else:self.render_detail()

    def _selected(self, current_row, *_):
        self.selected = self.indices[current_row] if 0 <= current_row < len(self.indices) else None
        self.render_detail()

    def render_detail(self, *_):
        valid = self.selected is not None
        for action in self.actions:action.setEnabled(valid)
        self.label_types.setEnabled(valid)
        if not valid:
            self.detail.setPlainText(EMPTY); self.product_title.clear(); return
        data = self.source[self.selected]
        if self.category == 'products':
            self.product_title.setText(data[0])
        self.detail.setPlainText(self.ports.detail_text(self.category,self.selected,self.label_types.currentText()))

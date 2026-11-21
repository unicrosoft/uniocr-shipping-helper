"""Scope confirmation only. Intentionally no printer or export implementation."""
from PySide6.QtWidgets import QCheckBox
from uni_ui.design import Prompt,row,multiline_edit

TITLE='증빙 인쇄 · 대상과 범위 확인'
BODY='현재 조회 자료의 출력 범위를 확인하는 시제품입니다. 실제 인쇄·회사 양식은 연결하지 않았습니다.'
ACTIONS=(('닫기','close'),('인쇄 · 양식 검토 중','print'))


class PrintScope(Prompt):
    def __init__(self,parent,snapshot):
        super().__init__(parent,TITLE,BODY,ACTIONS);self.snapshot=snapshot
        self.buttons['print'].setEnabled(False)
        self.freight=QCheckBox('운송비 마감');self.aj=QCheckBox('AJ 파레트 마감')
        self.freight.setChecked(True);self.aj.setChecked(True)
        self.summary=multiline_edit(read_only=True);self.summary.setMinimumSize(640,288)
        self.summary.setAccessibleName('현재 조회 자료의 출력 대상과 범위')
        self.add_content(row(self.freight,self.aj,stretch=True));self.add_content(self.summary)
        self.freight.toggled.connect(self.refresh);self.aj.toggled.connect(self.refresh);self.refresh()

    def refresh(self):
        snapshot=self.snapshot;lines=['조회 기간  '+' ~ '.join(snapshot.period)]
        if self.freight.isChecked():
            lines.extend(['운송비 대상  '+snapshot.carrier,f'운송비 내역  {len(snapshot.freight_rows)}건',
                '확정 운임 합계  '+(f'{snapshot.amount:,}원' if snapshot.amount is not None else '확인 필요')])
        if self.aj.isChecked():
            lines.extend([f'AJ 대상  전체 {len(snapshot.aj_rows)}건','문서 기재 수량 합계  '+
                (f'{snapshot.aj_quantity:,}판' if snapshot.aj_quantity is not None else '확인 필요')+' · 실제 이동과 별도'])
        if not self.freight.isChecked() and not self.aj.isChecked():lines.append('출력할 대상을 선택해 주세요.')
        lines.extend(['','선택 행만이 아닌 현재 조회 결과 전체가 대상입니다.','출력 항목·인쇄 양식은 별도 검토합니다.','실제 인쇄나 마감 완료 처리는 하지 않습니다.'])
        self.summary.setPlainText('\n'.join(lines))

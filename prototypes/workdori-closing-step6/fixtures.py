"""Existing approved N11 synthetic values. No real shipments or receipts."""
from closing_ui.ports import ClosingData

FREIGHT=tuple((carrier+f' {i+1:02d}',shipment,amount) for i in range(13)
    for carrier,shipment,amount in (('제이엘','합성 출고 A','160,000원'),('고쏙','합성 출고 B','180,000원')))
AJ=tuple((shipment+f' {i+1:02d}',quantity,state) for i in range(13)
    for shipment,quantity,state in (('합성 출고 A','12판','마감 확인 필요'),('합성 출고 B','3판','수량 확인 완료')))


class MemoryClosingPorts:
    def __init__(self,data=None):self.data=data if data is not None else ClosingData(('2026.11.01','2026.11.30'),FREIGHT,AJ,frozenset((0,)))
    def snapshot(self):return self.data

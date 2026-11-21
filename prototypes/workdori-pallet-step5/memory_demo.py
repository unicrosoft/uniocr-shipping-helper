"""Memory-only demonstration adapter. No DB, files, OCR or stock calculation."""
from fixtures import AJ,AJ_FORM,KPP_SUMMARY,KPP_TABLES

ROW_FIELDS=('전표 번호','발송일','발송처 회사명','도착처 회사명','파레트 유형','수량')


class MemoryPalletPorts:
    def __init__(self):self.data=AJ;self.forms={};self.save_count=0;self.review_count=0

    def aj_rows(self):return self.data
    def adjusted_rows(self):return frozenset((0,))

    def editor_values(self,index):
        values=dict(AJ_FORM)
        if index is not None:values.update(zip(ROW_FIELDS,self.data[index][:6]));values.update(self.forms.get(index,{}))
        return values

    def detail_text(self,index):
        a=self.data[index]
        return (f'전표번호  {a[0]}\n발송일  {a[1]}\n\n발송처  {a[2]}\n도착처  {a[3]}\n\n문서 기재  {a[4]} {a[5]}판\n'
            f'사용자 검수  {a[6]}\n실제 출고 수량  별도 확인 필요\n전표 마감  미완료\n\n원본·수량 변경 이력은 별도로 보존하는 배치입니다.')

    def save_aj(self,index,values):
        if set(values)!=set(AJ_FORM):raise ValueError('Unexpected preview fields')
        if index is not None and not 0<=index<len(self.data):raise ValueError('Preview row unavailable')
        target=len(self.data) if index is None else index
        row=tuple(values[key] for key in ROW_FIELDS)+('미검수',)
        rows=list(self.data);forms=dict(self.forms);forms[target]=dict(values)
        if index is None:rows.append(row)
        else:rows[index]=row
        self.data=tuple(rows);self.forms=forms;self.save_count+=1
        return target

    def confirm_quantity(self,index):
        rows=list(self.data);rows[index]=rows[index][:6]+('수량 확인 완료',)
        self.data=tuple(rows);self.review_count+=1

    def kpp_summary(self):return KPP_SUMMARY
    def kpp_tables(self):return KPP_TABLES

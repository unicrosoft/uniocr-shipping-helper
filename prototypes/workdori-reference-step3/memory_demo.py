"""Memory-only adapter for UI review. No repository, file writes or validation policy."""
from copy import deepcopy
from fixtures import CUSTOMERS, PRODUCTS, CUSTOMER_FORM, PRODUCT_FORM, PRICES, COMPANIES


class MemoryReferencePorts:
    def __init__(self):
        self.data = {'customers':deepcopy(CUSTOMERS),'products':deepcopy(PRODUCTS),
                     'prices':deepcopy(PRICES),'companies':deepcopy(COMPANIES)}
        self.forms = {}; self.fail_save = False; self.save_count = 0

    def rows(self, category):
        return tuple(tuple(row) for row in self.data[category])

    def editor_values(self, kind, index):
        product = kind.startswith('제품')
        values = dict(PRODUCT_FORM if product else CUSTOMER_FORM)
        if product and index is None:values['적재 기준'] = '사용자 확인 필요'
        if index is not None:
            keys = ('제품명','규격','박스당 제품 수량','라벨 종류','적재 기준') if product else ('거래처명','사업자번호','저장 구분','담당자','연락처','주소')
            values.update(zip(keys,self.data['products' if product else 'customers'][index]))
        form_key = (kind,index) if kind == '장소 등록' else ('products' if product else 'customers',index)
        values.update(self.forms.get(form_key,{}))
        return values

    def save(self, kind, index, values):
        if self.fail_save:raise OSError('Synthetic injected failure')
        values = dict(values)
        staged = deepcopy(self.data); forms = deepcopy(self.forms)
        if kind.startswith('제품'):
            category = 'products'; keys = ('제품명','규격','박스당 제품 수량','라벨 종류','적재 기준')
        else:
            category = 'customers'; keys = ('거래처명','사업자번호','저장 구분','담당자','연락처','주소')
        # Same six/five display values as the old prototype. Other form values
        # remain separate preview inputs; there is no real place/label linkage.
        if kind in ('제품 등록','거래처 등록'):
            stored_index = len(staged[category]); staged[category].append([values[k] for k in keys])
            forms[(category,stored_index)] = values
        elif kind in ('제품 수정','거래처 수정'):
            if index is None:raise ValueError('No selected synthetic record')
            staged[category][index] = [values[k] for k in keys]
            forms[(category,index)] = values
        elif kind == '장소 등록':
            forms[(kind,index)] = values
        else:raise ValueError('Unknown preview edit kind')
        self.data, self.forms = staged, forms
        self.save_count += 1

    def detail_text(self, category, index, label_type):
        data = self.data[category][index]
        if category == 'customers':
            return f'{data[0]}\n\n사업자번호  {data[1]}\n저장 구분  {data[2]}\n\n납품 장소  사천 물류센터\n주소  {data[5]}\n담당자  {data[3]}\n연락처  {data[4]}\n\n장소는 거래처에 연결됩니다. 임시저장과 출고 선택 가능 여부는 기존 규칙에 따릅니다.'
        if category == 'products':
            return '제품  '+data[0]+'\n규격  '+data[1]+'\n박스당 제품 수량  '+data[2]+'\n\n라벨 종류  '+label_type+'\n\n합성 라벨 입력 예시\n칸 수 10 / 한 줄당 제품 수량 25\n\n적재 기준  '+data[4]+'\n\n계산·파일 실행은 연결하지 않았습니다.'
        return data[1]+'\n\n회사명 표기\n'+data[0]+'\n\n담당·연락처\n합성 정보\n\n실제 회사 설정은 변경하지 않습니다.'

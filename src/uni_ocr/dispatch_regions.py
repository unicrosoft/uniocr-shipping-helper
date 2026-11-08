"""Conservative province recognition from stated places, without geocoding/default filling."""
from dataclasses import dataclass
import re,unicodedata

ALIASES={
 '서울':('서울특별시','서울시','서울'),'부산':('부산광역시','부산시','부산'),
 '대구':('대구광역시','대구시','대구'),'인천':('인천광역시','인천시','인천'),
 '광주':('광주광역시','광주시','광주'),'대전':('대전광역시','대전시','대전'),
 '울산':('울산광역시','울산시','울산'),'세종':('세종특별자치시','세종시','세종'),
 '경기':('경기도','경기'),'강원':('강원특별자치도','강원도','강원'),
 '충북':('충청북도','충북'),'충남':('충청남도','충남'),
 '전북':('전북특별자치도','전라북도','전북'),'전남':('전라남도','전남'),
 '경북':('경상북도','경북'),'경남':('경상남도','경남'),
 '제주':('제주특별자치도','제주도','제주')}


@dataclass(frozen=True)
class Region:
    province: str = ''
    eumseong: bool = False
    located: bool = False
    reason: str = '명시된 상·하차 권역 확인 필요'


def recognize(place):
    if not isinstance(place,str) or not place.strip():return Region(reason='장소 미입력')
    text=unicodedata.normalize('NFKC',place).strip()
    found={};eumseong=bool(re.search(r'음성(?:군|\s|$)',text))
    for province,aliases in ALIASES.items():
        for alias in aliases:
            # Explicit administrative names can be joined by OCR (e.g. 경기도수원시).
            suffix=r'(?=\s|$|[가-힣0-9]+(?:시|군|구|읍|면|동|로|길))'
            match=re.search(r'(?<![가-힣])'+re.escape(alias)+suffix,text)
            if match:found[province]=match;break
    if '경기' in found and '광주' in found and found['광주'].group() in ('광주','광주시'):found.pop('광주')
    if len(found)>1:return Region(reason='여러 시·도가 함께 기재됨 · 실제 장소 확인 필요')
    if not found:
        if eumseong:return Region('충북',True,True,'명시된 음성권 · 충북 음성권 업무 기준')
        return Region(reason='시·도를 식별할 근거 없음 · 지명을 임의 추정하지 않음')
    province,match=next(iter(found.items()))
    remainder=(text[:match.start()]+text[match.end():]).strip(' ,./()')
    # 경기 광주시 is not 광주광역시; bare ambiguous 광주시 is not promoted to a province.
    if province=='광주' and match.group()=='광주시':return Region(reason='광주시 표기만으로 광주광역시·경기 광주시를 구분할 수 없음')
    return Region(province,eumseong and province=='충북',bool(remainder),'원문 장소의 시·도 표기 사용' if remainder else '권역만 기재됨 · 구체 장소 확인 필요')

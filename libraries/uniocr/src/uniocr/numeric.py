"""Conservative copy-only proposals. Never mutate OCR words or image geometry."""
from dataclasses import dataclass
import re

# ASCII numbering and common decimal/thousands notation only. No locale conversion.
UNSIGNED = r'(?:[0-9Oo]+|[0-9Oo]{1,3}(?:,[0-9Oo]{3})+)(?:\.[0-9Oo]+)?'
EXPANDED_UNSIGNED = UNSIGNED.replace('[0-9Oo]','[0-9OoIlLSsBbZz]')
EXPANDED_FIELD = re.compile(rf'(?:[+-]?{EXPANDED_UNSIGNED}|\({EXPANDED_UNSIGNED}\))\Z',re.ASCII)
RUN = re.compile(r'[0-9OoIlLSsBbZz]+',re.ASCII)
SUBSTITUTIONS = str.maketrans({'O':'0','o':'0','I':'1','l':'1','L':'1','S':'5','s':'5','B':'8','b':'8','Z':'2','z':'2'})
AREA_CODES = frozenset(['02','031','032','033','041','042','043','044','051','052','053','054','055','061','062','063','064'])
PLATE_LETTERS = '가나다라마거너더러머버서어저고노도로모보소오조구누두루무부수우주바사아자배허하호'
PLATE = re.compile(rf'([0-9OoIlLSsBbZz]{{2,3}})([ \t]*)([{PLATE_LETTERS}])([ \t]*)([0-9OoIlLSsBbZz]{{4}})\Z')
PHONE_DASH = re.compile(r'([0-9OoIlLSsBbZz]{2,3})([ \t]*-[ \t]*)([0-9OoIlLSsBbZz]{3,4})([ \t]*-[ \t]*)([0-9OoIlLSsBbZz]{4})\Z')
PHONE_SPACE = re.compile(r'([0-9OoIlLSsBbZz]{2,3})([ \t]+)([0-9OoIlLSsBbZz]{3,4})([ \t]+)([0-9OoIlLSsBbZz]{4})\Z')


def _actual_digits(text):
    return sum('0' <= c <= '9' for c in text)


def _phone_format(text):
    match=PHONE_DASH.fullmatch(text) or PHONE_SPACE.fullmatch(text)
    if match:
        prefix,middle,last=(match.group(i).translate(SUBSTITUTIONS) for i in (1,3,5))
        valid=(prefix in {'010','070'} and len(middle)==4) or (prefix in AREA_CODES and len(middle) in (3,4))
        return valid and len(last)==4 and _actual_digits(text)>=2
    if not RUN.fullmatch(text) or _actual_digits(text)<2:
        return False
    candidate=text.translate(SUBSTITUTIONS)
    return ((candidate.startswith(('010','070')) and len(candidate)==11)
            or (candidate.startswith('02') and len(candidate) in (9,10))
            or (candidate[:3] in AREA_CODES and len(candidate) in (10,11)))


def _plate_format(text):
    match=PLATE.fullmatch(text)
    if not match or _actual_digits(text)<2:
        return False
    prefix=match.group(1).translate(SUBSTITUTIONS)
    return prefix!='00' and (len(prefix)==2 or not prefix.startswith('0'))


def _four_character_rules(text):
    rules=[]
    for run in RUN.findall(text):
        for start in range(0,len(run),4):
            block=run[start:start+4]
            digits=_actual_digits(block)
            if digits==len(block):
                continue
            if digits>=2:
                rules.append('4글자 보조 판별(실제 숫자 2개 이상)')
            elif len(block)==4 and digits>=1:
                # Explicit numeric context exception approved by the user.
                rules.append('명시한 숫자 문맥 예외(완전한 4글자 묶음·실제 숫자 1개)')
            else:
                return None
    return rules


def _field_rules(text):
    if not any(c in 'OoIlLSsBbZz' for c in text):
        return [] if EXPANDED_FIELD.fullmatch(text) else None
    # Structural validation takes precedence over four-character heuristics.
    if _phone_format(text):
        return ['국내 전화번호 지원 형식·자릿수 확인']
    if _plate_format(text):
        return ['차량번호 일반형(숫자 2~3자리·용도 한글·숫자 4자리) 확인']
    if not EXPANDED_FIELD.fullmatch(text) or not _actual_digits(text):
        return None
    if not any(c in 'IlLSsBbZz' for c in text):
        return ['기존 1.5 O/o 숫자 보정 조건']
    return _four_character_rules(text)


@dataclass(frozen=True)
class Correction:
    original: str
    corrected: str
    changes: int
    reason: str


def propose_numeric_correction(text, numeric_context=False):
    def unchanged(reason):
        return Correction(text,text,0,reason)
    if not numeric_context:
        return unchanged('숫자 전용 영역으로 지정한 경우에만 보정합니다.')
    tokens=list(re.finditer(r'\S+',text))
    if not tokens:
        return unchanged('선택한 영역에 인식된 글자가 없습니다.')
    if not any(c in 'OoIlLSsBbZz' for c in text):
        return unchanged('보정할 O/o/I/l/L/S/s/B/b/Z/z가 없습니다. 원본을 유지합니다.')
    rules=[]
    for line in text.splitlines():
        field=line.strip()
        if not field:
            continue
        # Spaces around phone separators and plate letters belong to the field.
        if _phone_format(field) or _plate_format(field):
            rules.extend(_field_rules(field) or [])
            continue
        if PHONE_DASH.fullmatch(field) or PHONE_SPACE.fullmatch(field):
            return unchanged('전화번호처럼 구분된 문자열이지만 지원 형식·자릿수 검증에 실패하여 보정하지 않았습니다.')
        for match in re.finditer(r'\S+',line):
            evidence=_field_rules(match.group())
            if evidence is None:
                return unchanged('혼합 코드·지원하지 않는 형식 또는 근거가 부족한 묶음이 있어 영역 전체를 보정하지 않았습니다.')
            rules.extend(evidence)
    corrected=text.translate(SUBSTITUTIONS)
    reasons=' / '.join(dict.fromkeys(rules))
    changes=sum(a!=b for a,b in zip(text,corrected))
    return Correction(text,corrected,changes,f'보정 근거: {reasons}. O/o→0, I/l/L→1, S/s→5, B/b→8, Z/z→2 후보입니다. 형식 일치가 실제 번호의 유효성이나 정답을 보장하지는 않습니다.')

"""Immutable, local business experience rules. No shipment data or road-time claims."""
from dataclasses import dataclass,asdict

REGIONS=('충북','경기','서울','전남','전북','경북','경남','부산','대구','인천','광주','대전','울산','세종','강원','충남','제주','기타')
ORIGINS=('음성권',)+REGIONS
PATTERNS={'same_day':'당일 상차·당일 하차','overnight':'오후 상차·익일 오전 하차 빈번','review':'운송 패턴 확인 필요'}
DAESO='충북 음성군 대소읍 대금로 888-8'
SINNAE='충북 음성 신내로 64-14'


@dataclass(frozen=True)
class Route:
    region: str
    minimum: int | None
    maximum: int | None
    pattern: str


@dataclass(frozen=True)
class Rules:
    origin: str = '음성권'
    work_start: int = 510
    lunch_start: int = 720
    lunch_end: int = 780
    work_end: int = 1080
    lead: int = 120
    safety_enabled: bool = True
    safety_loading: int = 960
    safety_request: int = 660
    routes: tuple[Route,...] = ()
    daeso: str = DAESO
    sinnaero: str = SINNAE

    def route(self,region):return next(r for r in self.routes if r.region==region)


def defaults():
    known={'충북':(60,120),'경기':(120,180),'서울':(120,180)}
    routes=tuple(Route(region,*known.get(region,(None,None)),
        'same_day' if region in known else 'overnight' if region in ('전남','전북','경북','경남') else 'review') for region in REGIONS)
    return Rules(routes=routes)


def validate(rules):
    if not isinstance(rules,Rules) or rules.origin not in ORIGINS:raise ValueError('이동시간의 기준 상차권역을 선택해 주세요.')
    values=(rules.work_start,rules.lunch_start,rules.lunch_end,rules.work_end,rules.safety_loading,rules.safety_request)
    if any(type(v) is not int or not 0<=v<1440 for v in values):raise ValueError('업무시간과 안전 권장시각을 확인해 주세요.')
    if not rules.work_start<rules.lunch_start<rules.lunch_end<rules.work_end:
        raise ValueError('업무 시작 < 점심 시작 < 점심 종료 < 업무 종료 순서로 입력해 주세요.')
    if type(rules.lead) is not int or rules.lead<0:raise ValueError('기사 섭외 여유시간은 0분 이상으로 입력해 주세요.')
    if any(not isinstance(v,str) or not v.strip() or len(v)>32767 or '\x00' in v for v in (rules.daeso,rules.sinnaero)):
        raise ValueError('두 기본 상차지의 주소를 입력해 주세요.')
    if type(rules.safety_enabled) is not bool or rules.safety_request>=rules.safety_loading:
        raise ValueError('안전 권장시각은 해당 상차시각보다 이르게 입력해 주세요.')
    if not isinstance(rules.routes,tuple) or len(rules.routes)!=len(REGIONS) or any(not isinstance(r,Route) for r in rules.routes) or {r.region for r in rules.routes}!=set(REGIONS):raise ValueError('권역별 규칙을 모두 확인해 주세요.')
    for route in rules.routes:
        if not isinstance(route,Route) or route.pattern not in PATTERNS:raise ValueError('권역별 운송 패턴을 선택해 주세요.')
        if route.minimum is None and route.maximum is None:continue
        if any(type(v) is not int or v<0 for v in (route.minimum,route.maximum)) or route.minimum>route.maximum:
            raise ValueError(route.region+' 이동시간의 최소·최대 범위를 확인해 주세요.')
    return rules


def encode(rules):
    data=asdict(validate(rules));data['routes']=list(data['routes'])
    return {'version':1,**data}


def decode(value):
    if not isinstance(value,dict) or value.get('version')!=1 or set(value)!={'version',*Rules.__dataclass_fields__}:
        raise ValueError('지원하지 않는 배차 규칙 설정입니다.')
    data={k:v for k,v in value.items() if k!='version'}
    if not isinstance(data['routes'],list):raise ValueError('권역별 규칙을 확인해 주세요.')
    try:data['routes']=tuple(Route(**r) for r in data['routes']);return validate(Rules(**data))
    except (TypeError,AttributeError) as exc:raise ValueError('배차 규칙 형식을 확인해 주세요.') from exc

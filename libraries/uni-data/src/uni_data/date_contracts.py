"""Saved date provenance validation, without classification or recognition."""
from datetime import date
import re

DATE_FIELDS=('request_date','loading_date','unloading_date','visit_date')


BASIS_CAPTIONS={'explicit':'원문 연도 명시','current_year':'접수 연도 적용','context':'문서 문맥 추정','needs_review':'확인 필요'}


def read_estimates(values):
    if not isinstance(values,dict) or set(values)-{'request_date','loading_date','unloading_date','visit_date'}:raise ValueError('invalid year estimates')
    for value in values.values():
        if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:raise ValueError('invalid year reference')
    return dict(values)


def read_provenance(values):
    from copy import deepcopy
    if not isinstance(values,dict) or set(values)-set(DATE_FIELDS):raise ValueError('invalid date provenance')
    for entry in values.values():
        if not isinstance(entry,dict) or entry.get('kind') not in BASIS_CAPTIONS:raise ValueError('invalid date basis')
        if entry.get('reason') not in ('literal_year','intake_year','document_year','year_boundary','missing','invalid_or_conflicting'):raise ValueError('invalid date reason')
        for key in ('value','reference_date'):
            value=entry.get(key)
            if not isinstance(value,str) or (value and date.fromisoformat(value).isoformat()!=value):raise ValueError('invalid date value')
        for key in ('raw_values','interpreted_values'):
            if not isinstance(entry.get(key),list) or not all(isinstance(v,str) for v in entry[key]):raise ValueError('invalid date inputs')
        for key in ('origins','year_evidence'):
            if not isinstance(entry.get(key),list):raise ValueError('invalid date origins')
            for origin in entry[key]:
                if (not isinstance(origin,dict) or not isinstance(origin.get('source_id'),str) or not re.fullmatch('[0-9a-f]{32}',origin['source_id'])
                    or type(origin.get('page')) is not int or origin['page']<0 or not isinstance(origin.get('words'),list)
                    or not origin['words'] or any(type(i) is not int or i<0 for i in origin['words'])):raise ValueError('invalid date origin')
                if key=='year_evidence' and (type(origin.get('year')) is not int or not 1<=origin['year']<=9999):raise ValueError('invalid context year')
                if origin.get('version')!='used':raise ValueError('invalid OCR version')
    return deepcopy(values)

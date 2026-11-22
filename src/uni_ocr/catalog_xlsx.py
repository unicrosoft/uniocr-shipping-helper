"""Bounded, offline XLSX reader and explicit reviewed-row commits.

No formulas, links or macros are executed. Decoded cell values and original XLSX
bytes are retained; merged cells are never filled. Does not discover any DB.
"""
from dataclasses import dataclass
from datetime import date, datetime, time
from hashlib import sha256
from io import BytesIO
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, BadZipFile
import json

from shipping_store import ShippingError, timestamp
from uni_data.catalog_data import PRODUCT_FIELDS, PRICE_FIELDS, encode

MAX_FILE = 32 * 1024 * 1024
MAX_UNPACKED = 128 * 1024 * 1024
MAX_ENTRIES = 4096
MAX_ROWS = 10000
MAX_COLUMNS = 100
MAX_CELLS = 250000
MAX_XML_ELEMENTS = 2000000


@dataclass(frozen=True)
class Cell:
    coordinate: str
    text: str
    kind: str


@dataclass(frozen=True)
class Sheet:
    name: str
    rows: tuple
    merged: tuple


@dataclass(frozen=True)
class Document:
    filename: str
    source: bytes
    digest: str
    sheets: tuple


def _cancelled(cancel):
    if cancel is not None and cancel.is_set():
        raise ShippingError('엑셀 읽기를 취소했습니다. 기존 자료는 변경하지 않았습니다.')


def read(path, cancel=None):
    path = Path(path)
    if path.suffix.lower() != '.xlsx':
        raise ShippingError('이번에는 .xlsx 파일만 지원합니다. 원본 파일은 변경하지 않았습니다.')
    try:
        with path.open('rb') as stream:
            source = stream.read(MAX_FILE + 1)
        return decode(source, path.name, cancel)
    except (OSError, BadZipFile, ValueError) as exc:
        raise ShippingError('엑셀 파일을 읽지 못했습니다. 파일과 권한을 확인해 주세요. 기존 자료는 유지합니다.') from exc


def decode(source, filename, cancel=None):
    """Technical resource limits reject the whole file, never silently truncate."""
    if not isinstance(source, bytes) or len(source) > MAX_FILE:
        raise ShippingError('파일이 안전 판독 한계(32MB)를 넘었습니다. 시트를 나눈 사본으로 다시 시도해 주세요.')
    from defusedxml.ElementTree import iterparse
    from openpyxl.xml import DEFUSEDXML
    from openpyxl import load_workbook
    if not DEFUSEDXML:
        raise ShippingError('안전한 엑셀 판독기를 사용할 수 없습니다. 파일을 열지 않았습니다.')
    _cancelled(cancel)
    merged = {}; numeric = {}; cell_count=0; elements=0
    try:
        with ZipFile(BytesIO(source)) as archive:
            entries = archive.infolist(); names = [r.filename for r in entries]
            if len(entries) > MAX_ENTRIES or sum(r.file_size for r in entries) > MAX_UNPACKED:
                raise ShippingError('엑셀 압축 해제 크기·파일 수가 안전 판독 한계를 넘었습니다. 일부만 가져오지 않았습니다.')
            if len(names) != len(set(names)) or any(PurePosixPath(n).is_absolute() or '..' in PurePosixPath(n).parts or '\\' in n for n in names):
                raise ShippingError('엑셀 내부 파일 경로를 확인하지 못했습니다.')
            if any('vbaproject' in n.lower() for n in names):
                raise ShippingError('매크로가 포함된 파일은 이번 가져오기 대상이 아닙니다.')
            for name in names:
                _cancelled(cancel)
                if name.endswith(('.xml', '.rels')):
                    worksheet=name.startswith('xl/worksheets/') and name.endswith('.xml')
                    merges=[]; numbers={}
                    with archive.open(name) as stream:
                        for _,e in iterparse(stream,events=('end',),forbid_dtd=True):
                            elements+=1
                            if elements%256==0:_cancelled(cancel)
                            if elements>MAX_XML_ELEMENTS:
                                raise ShippingError('엑셀 내부 요소가 안전 판독 한계를 넘었습니다. 파일을 나눈 사본으로 다시 시도해 주세요.')
                            tag=e.tag.rsplit('}',1)[-1]
                            if worksheet and tag=='c':
                                cell_count+=1
                                if cell_count>MAX_CELLS:raise ShippingError('실제 셀 수가 안전 판독 한계(250,000셀)를 넘었습니다.')
                                from openpyxl.utils.cell import coordinate_to_tuple
                                coordinate=e.attrib.get('r','')
                                if coordinate:
                                    rr,cc=coordinate_to_tuple(coordinate)
                                    if rr>MAX_ROWS or cc>MAX_COLUMNS:raise ShippingError('실제 셀 좌표가 안전 판독 행·열 한계를 넘었습니다.')
                                # Keep numeric XML text exactly; do not round-trip
                                # prices through Python float before user review.
                                if e.attrib.get('t','n')=='n' and not any(ch.tag.rsplit('}',1)[-1]=='f' for ch in e):
                                    v=next((ch.text for ch in e if ch.tag.rsplit('}',1)[-1]=='v'),None)
                                    if coordinate and v is not None:numbers[coordinate]=v
                                e.clear()
                            elif worksheet and tag=='mergeCell':merges.append(e.attrib.get('ref',''));e.clear()
                            elif not worksheet or tag in ('row','sheetData'):e.clear()
                    if worksheet:merged[name]=tuple(merges);numeric[name]=numbers
        workbook = load_workbook(BytesIO(source), read_only=True, data_only=False, keep_links=False)
        sheets = []; count = 0
        try:
            for ws in workbook.worksheets:
                if (ws.max_row or 0) > MAX_ROWS or (ws.max_column or 0) > MAX_COLUMNS:
                    raise ShippingError('시트의 행·열이 안전 판독 한계(10,000행·100열)를 넘었습니다. 일부만 가져오지 않았습니다.')
                # Ignore declared dimensions while iterating: understated dimensions
                # must not hide real rows. The same limits apply to actual cells.
                ws.reset_dimensions(); rows = []
                for index, row in enumerate(ws.iter_rows(), 1):
                    _cancelled(cancel); count += len(row)
                    if index > MAX_ROWS or len(row) > MAX_COLUMNS or count > MAX_CELLS:
                        raise ShippingError('실제 셀 수가 안전 판독 한계(250,000셀)를 넘었습니다. 일부만 가져오지 않았습니다.')
                    cells = []
                    from openpyxl.utils import get_column_letter
                    for column, cell in enumerate(row, 1):
                        value = cell.value
                        text = '' if value is None else value.isoformat() if isinstance(value, (date, datetime, time)) else str(value)
                        if cell.data_type=='n' and value is not None:
                            text=numeric.get(ws._worksheet_path,{}).get(get_column_letter(column)+str(index),text)
                        cells.append(Cell(get_column_letter(column)+str(index), text, 'blank' if value is None else cell.data_type))
                    rows.append(tuple(cells))
                sheets.append(Sheet(ws.title, tuple(rows), merged.get(ws._worksheet_path, ())))
        finally:
            workbook.close()
    except ShippingError:
        raise
    except Exception as exc:
        raise ShippingError('엑셀의 내부 형식을 안전하게 읽지 못했습니다. 기존 자료와 원본은 변경하지 않았습니다.') from exc
    return Document(Path(filename).name, source, sha256(source).hexdigest(), tuple(sheets))


def candidate(document, sheet_index, row_number, mapping, kind):
    fields = PRODUCT_FIELDS if kind == 'products' else PRICE_FIELDS if kind == 'prices' else ()
    if not fields or not mapping or any(f not in fields or type(c) is not int or c < 0 for f,c in mapping.items()):
        raise ShippingError('가져올 항목과 열을 직접 연결해 주세요.')
    if kind == 'prices' and any(f in mapping for f in ('customer_id','product_id','tax')):
        raise ShippingError('거래처·제품·세금 조건은 검수창에서 직접 선택해 주세요.')
    try:
        source_row = document.sheets[sheet_index].rows[row_number-1]
        if row_number < 1 or sheet_index < 0:
            raise IndexError()
        cells = {f:source_row[c] if c < len(source_row) else Cell('', '', 'blank') for f,c in mapping.items()}
    except (IndexError, TypeError) as exc:
        raise ShippingError('선택한 시트·행을 찾지 못했습니다.') from exc
    if any(c.kind in ('f','e') for c in cells.values()):
        raise ShippingError('연결한 셀에 수식·오류가 있습니다. 자동 계산하지 않습니다. 해당 행은 제외하고 직접 입력해 주세요.')
    return {f:c.text for f,c in cells.items()}


def commit(owner, document, decisions):
    """All explicitly checked decisions succeed together or nothing is written."""
    if not decisions:
        raise ShippingError('검수 후 반영할 행을 직접 선택해 주세요.')
    # The frozen Document is produced by the reader worker. Check the retained
    # bytes without parsing XML again on the GUI/store owner thread.
    if not isinstance(document, Document) or sha256(document.source).hexdigest() != document.digest:
        raise ShippingError('검수 원본이 달라졌습니다. 파일을 다시 읽어 주세요.')
    from uuid import uuid4
    results = []; seen = set(); batch = uuid4().hex
    with owner._transaction():
        owner.connection.execute('INSERT INTO catalog_imports VALUES(?,?,?,?,?)',
                                 (batch,timestamp(),document.filename,document.digest,document.source))
        for d in decisions:
            kind = d['kind']; sheet = document.sheets[d['sheet']].name; number = d['row']
            marker = (sheet, number, kind)
            if marker in seen:
                raise ShippingError('같은 원본 행을 중복 선택했습니다. 기존 자료는 변경하지 않았습니다.')
            seen.add(marker)
            if owner.connection.execute('SELECT 1 FROM catalog_import_rows r JOIN catalog_imports i ON i.id=r.import_id WHERE i.sha256=? AND r.sheet=? AND r.row_number=? AND r.kind=?', (document.digest,sheet,number,kind)).fetchone():
                raise ShippingError('이미 반영한 원본 행입니다. 기존 자료에서 수정해 주세요. 중복 반영하지 않았습니다.')
            original = candidate(document, d['sheet'],number,d['mapping'],kind)
            before = owner.catalog.get(kind,d['identifier']) if d.get('identifier') else None
            value = owner.catalog.save(kind,d['values'],identifier=d.get('identifier'),revision=d['revision'],
                                       state=d['state'],active=d['active'],expected=d.get('expected'))
            review = dict(mapping=d['mapping'], original=original, values=d['values'], before=before, after=value,
                          cells=[dict(coordinate=c.coordinate,text=c.text,kind=c.kind) for c in document.sheets[d['sheet']].rows[number-1]],
                          merged=document.sheets[d['sheet']].merged)
            owner.connection.execute('INSERT INTO catalog_import_rows(import_id,sheet,row_number,kind,entity_id,review_json) VALUES(?,?,?,?,?,?)', (batch,sheet,number,kind,value['id'],encode(review)))
            results.append(value)
    return results

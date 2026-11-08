"""Additive document archive inside the shipping DB; registration shares its transaction."""
from dataclasses import dataclass, asdict
import hashlib
import json
import os
from pathlib import Path
import re
import struct
from uuid import uuid4
from shipping_store import ShippingError, timestamp
from request_document import RequestPacket, SourceEvidence, PageEvidence, word_data, read_words


TABLES = {
    'request_archive_meta':{'version'},
    'request_bundles':{'id','shipment_id','created_at','engine_json','classification_json','reviewed_json','assignments_json'},
    'request_sources':{'id','bundle_id','position','name','media_type','sha256','original'},
    'request_pages':{'source_id','page_index','width','height','rotation','enhanced','image','image_sha256','words_json','original_words_json'},
}


@dataclass(frozen=True)
class RegistrationEvidence:
    packet: RequestPacket
    classification: dict
    assignments: tuple = ()


def validate_extension(connection):
    found={r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'request_%'")}
    relevant=found & set(TABLES)
    if not relevant:return False
    if relevant != set(TABLES):
        raise ShippingError('요청서 보관 구조를 확인하지 못했습니다. 데이터를 초기화하지 않았습니다. 정상 백업을 확인해 주세요.')
    versions=[row[0] for row in connection.execute('SELECT version FROM request_archive_meta')]
    if versions != [1]:raise ShippingError('이 요청서 보관 버전은 지원하지 않습니다. 기존 데이터는 변경하지 않았습니다.')
    for name,columns in TABLES.items():
        if {row[1] for row in connection.execute('PRAGMA table_info('+name+')')} != columns:
            raise ShippingError('요청서 보관 구조를 확인하지 못했습니다. 기존 데이터는 변경하지 않았습니다.')
    return True


def create_extension(connection):
    # Individual statements keep CREATE and all blobs in the caller's transaction.
    if validate_extension(connection):return
    statements=[
        'CREATE TABLE request_archive_meta (version INTEGER NOT NULL)',
        'INSERT INTO request_archive_meta VALUES (1)',
        '''CREATE TABLE request_bundles (id TEXT PRIMARY KEY,shipment_id TEXT NOT NULL UNIQUE REFERENCES shipments(id),
           created_at TEXT NOT NULL,engine_json TEXT NOT NULL,classification_json TEXT NOT NULL,
           reviewed_json TEXT NOT NULL,assignments_json TEXT NOT NULL)''',
        '''CREATE TABLE request_sources (id TEXT PRIMARY KEY,bundle_id TEXT NOT NULL REFERENCES request_bundles(id),
           position INTEGER NOT NULL,name TEXT NOT NULL,media_type TEXT NOT NULL,sha256 TEXT NOT NULL,
           original BLOB NOT NULL,UNIQUE(bundle_id,position))''',
        '''CREATE TABLE request_pages (source_id TEXT NOT NULL REFERENCES request_sources(id),page_index INTEGER NOT NULL,
           width INTEGER NOT NULL,height INTEGER NOT NULL,rotation INTEGER NOT NULL,enhanced INTEGER NOT NULL,
           image BLOB NOT NULL,image_sha256 TEXT NOT NULL,words_json TEXT NOT NULL,original_words_json TEXT NOT NULL,
           PRIMARY KEY(source_id,page_index))''',
    ]
    for statement in statements:connection.execute(statement)


def validate_packet(packet):
    try:_validate_packet(packet)
    except ShippingError:raise
    except (ValueError,TypeError,KeyError,AttributeError,struct.error) as exc:
        raise ShippingError('요청서 또는 OCR 보관 정보를 확인하지 못했습니다. 기존 데이터는 변경하지 않았습니다.') from exc


def _validate_packet(packet):
    if not packet.sources:raise ShippingError('등록할 요청서가 없습니다.')
    ids=set()
    for source in packet.sources:
        if source.id in ids or not re.fullmatch('[0-9a-f]{32}',source.id):raise ShippingError('요청서 식별 정보를 확인하지 못했습니다.')
        ids.add(source.id)
        if Path(source.name).name!=source.name or source.media_type not in ('application/pdf','image/png','image/jpeg'):
            raise ShippingError('요청서 파일 정보를 확인하지 못했습니다.')
        if not source.data or hashlib.sha256(source.data).hexdigest()!=source.sha256:
            raise ShippingError('요청서 원본 확인에 실패했습니다. 등록하지 않았습니다.')
        if not source.pages or [p.index for p in source.pages]!=list(range(len(source.pages))):
            raise ShippingError('요청서 페이지 정보를 확인하지 못했습니다.')
        for page in source.pages:
            if page.width<=0 or page.height<=0 or page.width*page.height>60_000_000:
                raise ShippingError('요청서 페이지 이미지의 크기를 확인해 주세요.')
            if page.rotation not in (0,1,2,3) or not page.image.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ShippingError('요청서 페이지 이미지를 확인하지 못했습니다.')
            if struct.unpack('>II',page.image[16:24])!=(page.width,page.height):
                raise ShippingError('요청서 이미지와 OCR 좌표 크기가 다릅니다.')
            for words in (page.words,page.original_words):
                read_words(word_data(words))


def append_evidence(connection, record, evidence):
    validate_packet(evidence.packet)
    create_extension(connection)
    bundle=uuid4().hex
    connection.execute('INSERT INTO request_bundles VALUES (?,?,?,?,?,?,?)',
        (bundle,record.id,timestamp(),json.dumps(evidence.packet.engine,ensure_ascii=False),
         json.dumps(evidence.classification,ensure_ascii=False),json.dumps(asdict(record),ensure_ascii=False),
         json.dumps(evidence.assignments,ensure_ascii=False)))
    for position,source in enumerate(evidence.packet.sources):
        connection.execute('INSERT INTO request_sources VALUES (?,?,?,?,?,?,?)',
            (source.id,bundle,position,source.name,source.media_type,source.sha256,source.data))
        for page in source.pages:
            connection.execute('INSERT INTO request_pages VALUES (?,?,?,?,?,?,?,?,?,?)',
                (source.id,page.index,page.width,page.height,page.rotation,page.enhanced,page.image,
                 hashlib.sha256(page.image).hexdigest(),json.dumps(word_data(page.words),ensure_ascii=False),
                 json.dumps(word_data(page.original_words),ensure_ascii=False)))


def has_evidence(connection, shipment_id):
    return bool(validate_extension(connection) and connection.execute(
        'SELECT 1 FROM request_bundles WHERE shipment_id=?',(shipment_id,)).fetchone())


def load_evidence(connection, shipment_id):
    if not validate_extension(connection):return None
    row=connection.execute('SELECT * FROM request_bundles WHERE shipment_id=?',(shipment_id,)).fetchone()
    if row is None:return None
    try:
        sources=[]
        for source in connection.execute('SELECT * FROM request_sources WHERE bundle_id=? ORDER BY position',(row['id'],)):
            pages=[]
            for p in connection.execute('SELECT * FROM request_pages WHERE source_id=? ORDER BY page_index',(source['id'],)):
                if hashlib.sha256(p['image']).hexdigest()!=p['image_sha256']:raise ValueError('image checksum')
                pages.append(PageEvidence(p['page_index'],p['width'],p['height'],p['rotation'],bytes(p['image']),
                    read_words(json.loads(p['words_json'])),read_words(json.loads(p['original_words_json'])),bool(p['enhanced'])))
            sources.append(SourceEvidence(source['id'],source['name'],source['media_type'],bytes(source['original']),source['sha256'],tuple(pages)))
        packet=RequestPacket(tuple(sources),json.loads(row['engine_json']))
        validate_packet(packet)
        return {'packet':packet,'classification':json.loads(row['classification_json']),
                'reviewed':json.loads(row['reviewed_json']),'assignments':json.loads(row['assignments_json']),
                'created_at':row['created_at']}
    except (ValueError,KeyError,TypeError,struct.error) as exc:
        raise ShippingError('보관한 요청서 또는 OCR 결과를 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다. 정상 백업을 확인해 주세요.') from exc


def export_original(source, destination):
    path=Path(destination)
    expected={'application/pdf':{'.pdf'},'image/png':{'.png'},'image/jpeg':{'.jpg','.jpeg'}}[source.media_type]
    if path.suffix.lower() not in expected:
        raise ShippingError('원본과 같은 파일 형식의 새 파일명을 선택해 주세요.')
    temporary=path.with_name(path.name+'.'+uuid4().hex+'.partial')
    try:
        with temporary.open('xb') as output:
            output.write(source.data)
            output.flush()
            os.fsync(output.fileno())
        if os.name=='nt':os.rename(temporary,path)
        else:os.link(temporary,path)
    except FileExistsError as exc:
        raise ShippingError('기존 파일은 덮어쓰지 않습니다. 새 파일 이름을 선택해 주세요.') from exc
    except OSError as exc:
        raise ShippingError('원본을 내보내지 못했습니다. 저장 위치·권한·공간을 확인해 주세요. DB 원본은 유지됩니다.') from exc
    finally:
        if temporary.exists():temporary.unlink()

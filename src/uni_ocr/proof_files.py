"""Owned local proof bytes. No OCR, external opener, path persistence or network."""
from dataclasses import dataclass
import hashlib
from pathlib import Path,PureWindowsPath
from request_document import BytesDocument,RequestError
from shipping_store import ShippingError

KINDS={'receipt':'영수증','delivery_receipt':'인수증','statement':'거래명세서','pallet_slip':'파레트 전표'}
PALLETS={'unknown':'미확인','yes':'파레트 출고 있음','no':'파레트 출고 없음'}


@dataclass(frozen=True)
class ProofFile:
    name:str
    media_type:str
    data:bytes
    sha256:str


def validate(file):
    if (not isinstance(file,ProofFile) or not isinstance(file.name,str) or not file.name.strip()
            or '\x00' in file.name or PureWindowsPath(file.name).name!=file.name
            or '/' in file.name or '\\' in file.name or ':' in file.name
            or not isinstance(file.data,bytes) or not file.data
            or hashlib.sha256(file.data).hexdigest()!=file.sha256):
        raise ShippingError('증빙 파일 정보를 확인하지 못했습니다. 기존 자료는 유지됩니다.')
    document=None
    try:
        document=BytesDocument(file.data,file.name)
        if document.media_type!=file.media_type:raise RequestError('format')
    except (RequestError,MemoryError) as exc:
        raise ShippingError('증빙을 읽지 못했습니다. PDF/JPG/PNG 형식·손상·암호·이미지 크기를 확인해 주세요. 기존 자료는 유지됩니다.') from exc
    finally:
        if document is not None:document.close()
    return file


def load(path):
    path=Path(path)
    try:
        if not path.is_file():raise OSError('not a regular file')
        data=path.read_bytes()
        media={'.pdf':'application/pdf','.png':'image/png','.jpg':'image/jpeg','.jpeg':'image/jpeg'}.get(path.suffix.lower(),'')
        return validate(ProofFile(path.name,media,data,hashlib.sha256(data).hexdigest()))
    except (OSError,MemoryError) as exc:
        raise ShippingError('증빙 파일을 읽지 못했습니다. 위치·권한·여유 메모리를 확인해 주세요. 첨부하지 않았습니다.') from exc


def export(file,path):
    validate(file)
    from request_storage import export_original
    export_original(file,path)

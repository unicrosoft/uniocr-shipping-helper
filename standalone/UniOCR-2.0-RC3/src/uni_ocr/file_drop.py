"""Validate document URLs without opening or modifying their contents."""
from pathlib import Path


class FileDropError(Exception):
    pass


def document_paths_from_mime(mime):
    message = 'PDF, JPG, JPEG, PNG 파일만 끌어 놓아 주세요. 기존 작업은 유지됩니다.'
    if not mime.hasUrls():
        raise FileDropError(message)
    urls = mime.urls()
    if not urls:
        raise FileDropError(message)
    paths = []
    for url in urls:
        if not url.isLocalFile():
            raise FileDropError(message)
        path = Path(url.toLocalFile())
        if path.suffix.lower() not in {'.pdf', '.jpg', '.jpeg', '.png'}:
            raise FileDropError(message)
        paths.append(str(path))
    # Existence and permissions are checked by the existing document worker.
    # Drag-over events do not perform filesystem I/O on the GUI thread.
    return paths

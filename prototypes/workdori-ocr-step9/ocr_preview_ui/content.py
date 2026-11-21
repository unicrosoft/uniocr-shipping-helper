"""Caller-provided display content; not an OCR packet or persistence format."""
from dataclasses import dataclass


@dataclass(frozen=True)
class PreviewContent:
    source_text:str
    fields:tuple[tuple[str,str],...]
    date_basis:str

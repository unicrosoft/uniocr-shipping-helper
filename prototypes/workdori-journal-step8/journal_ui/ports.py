"""Presentation contract only; no event capture, aggregation or storage format."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class LogRow:
    key:str
    time:str
    action:str
    summary:str
    detail:str


@dataclass(frozen=True)
class DailySnapshot:
    day:str
    rows:tuple[LogRow,...]
    counts:tuple[tuple[str,str],...]


@dataclass(frozen=True)
class ManualSnapshot:
    day:str
    titles:tuple[str,...]
    body:str


class JournalPorts(Protocol):
    def snapshot(self,day:str)->DailySnapshot: ...
    def comment(self,day:str)->str: ...
    def save_comment(self,day:str,text:str)->None:
        """Explicit caller request. Failure must preserve the previous value."""
        ...
    def manual_preview(self)->ManualSnapshot: ...

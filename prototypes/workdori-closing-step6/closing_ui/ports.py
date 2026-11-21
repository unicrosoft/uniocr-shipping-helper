"""Caller-owned UI snapshots, not a database format or closing policy."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ClosingData:
    period:tuple[str,str]
    freight_rows:tuple[tuple[str,str,str],...]
    aj_rows:tuple[tuple[str,str,str],...]
    adjusted_aj:frozenset[int]=frozenset()


@dataclass(frozen=True)
class RecordSelection:
    section:str
    source_index:int
    values:tuple[str,str,str]


@dataclass(frozen=True)
class PrintSnapshot:
    period:tuple[str,str]
    carrier:str
    freight_rows:tuple[tuple[str,str,str],...]
    aj_rows:tuple[tuple[str,str,str],...]
    amount:int|None
    aj_quantity:int|None


class ClosingPorts(Protocol):
    def snapshot(self)->ClosingData: ...

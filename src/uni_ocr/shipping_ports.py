"""Explicit UI integration ports. No menu implementation or OCR window dependency."""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class WorkspacePorts:
    copy_owner: object
    is_closing: Callable[[], bool]
    reveal: Callable[[], None]


@dataclass(frozen=True)
class ShippingPorts:
    clipboard: object | None = None
    current_request: Callable[[], tuple] | None = None
    ocr_busy: Callable[[], bool] = lambda: False
    is_closing: Callable[[], bool] = lambda: False
    reveal: Callable[[], None] = lambda: None
    request_exit: Callable[[], None] | None = None

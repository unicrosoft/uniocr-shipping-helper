"""Owned document resources and view snapshots, kept only for this process."""
from dataclasses import dataclass, field
from PySide6.QtGui import QTransform


@dataclass(frozen=True)
class DocumentSnapshot:
    document: object
    source_image: object
    page_image: object
    page_index: int
    pages: dict = field(default_factory=dict)


@dataclass(frozen=True)
class PageSnapshot:
    source_image: object
    page_image: object
    page_index: int


@dataclass(frozen=True)
class FileSessionState:
    view: object
    pages: dict


@dataclass(frozen=True)
class FileViewState:
    page: int
    rotation: int
    enhanced: bool
    words: tuple
    selected: tuple
    undo: tuple | None
    page_rotations: dict
    orientations: dict
    transform: object
    horizontal: int
    vertical: int
    center: object
    view_size: tuple
    review_position: int | None = None
    original_words: tuple = ()
    orientation_originals: dict = field(default_factory=dict)

    @classmethod
    def capture(cls, window):
        view = window.view
        orientations = {angle: (tuple(words), None if undo is None else tuple(undo), tuple(selected))
                        for angle, (words, undo, selected) in window.orientation_states.items()}
        return cls(window.current_page, window.rotation, window.current_enhanced,
                   tuple(view.words), tuple(view.selected),
                   None if window.region_undo is None else tuple(window.region_undo),
                   dict(window.page_rotations), orientations, QTransform(view.transform()),
                   view.horizontalScrollBar().value(), view.verticalScrollBar().value(),
                   view.mapToScene(view.viewport().rect().center()),
                   (view.width(), view.height()), view.review_position,
                   tuple(window.original_words), dict(window.orientation_originals))

    def restore_view(self, view):
        view.setTransform(QTransform(self.transform))
        if self.view_size == (view.width(), view.height()):
            view.horizontalScrollBar().setValue(self.horizontal)
            view.verticalScrollBar().setValue(self.vertical)
        else:
            view.centerOn(self.center)
        view.select(self.selected)
        view.restore_review_position(self.review_position)
        view.zoom_changed.emit(round(view.transform().m11() * 100))

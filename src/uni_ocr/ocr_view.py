"""OCR document viewport, independent of application windows and shipping."""
from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import QPixmap, QPen, QColor, QBrush, QPolygonF, QPainter
from PySide6.QtWidgets import QApplication, QGraphicsView, QGraphicsScene
from core import selection_text, needs_review


class PageView(QGraphicsView):
    copy_requested = Signal(str)
    selection_changed = Signal(int)
    zoom_changed = Signal(int)
    region_selected = Signal(object)
    review_changed = Signal()

    def __init__(self):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setBackgroundBrush(QColor('#e7ebf1'))
        self.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.words = []
        self.polygons = []
        self.selected = set()
        self.overlays = []
        self.origin = None
        self.rubber = None
        self.dragged = False
        self.region_mode = False
        self.show_uncertain = True
        self.review_marks = []
        self.review_indices = ()
        self.review_position = None
        self.review_highlight = None
        self.setAccessibleName('원본 문서. 단어 더블클릭으로 복사, 드래그로 여러 단어 선택')

    def set_page(self, image, words):
        self.scene().clear()
        self.review_highlight = None
        self.rubber = None
        self.origin = None
        self.words, self.selected, self.overlays, self.review_marks = words, set(), [], []
        self.polygons = [QPolygonF([QPointF(*p) for p in w.polygon]) for w in words]
        self.rebuild_review_navigation()
        self.scene().addPixmap(QPixmap.fromImage(image))
        self.scene().setSceneRect(QRectF(0, 0, image.width(), image.height()))
        self.refresh_review_marks()
        self.fit_page()
        self.selection_changed.emit(0)

    def select(self, indices):
        for item in self.overlays:
            self.scene().removeItem(item)
        self.overlays = []
        self.selected = set(indices)
        for i in sorted(self.selected):
            item = self.scene().addPolygon(self.polygons[i], QPen(QColor('#2563eb'), 1), QBrush(QColor(37, 99, 235, 60)))
            item.setZValue(1)
            self.overlays.append(item)
        self.selection_changed.emit(len(self.selected))

    def selected_text(self):
        return selection_text([self.words[i] for i in self.selected])

    def replace_words(self, words):
        self.select([])
        self.words = list(words)
        self.polygons = [QPolygonF([QPointF(*p) for p in w.polygon]) for w in words]
        self.rebuild_review_navigation()
        self.refresh_review_marks()
        self.selection_changed.emit(0)

    def refresh_review_marks(self):
        for item in self.review_marks:
            self.scene().removeItem(item)
        self.review_marks = []
        if not self.show_uncertain:
            return
        pen = QPen(QColor('#b56b00'),1.5,Qt.PenStyle.DashLine)
        pen.setCosmetic(True)
        for word,polygon in zip(self.words,self.polygons):
            if needs_review(word):
                item=self.scene().addPolygon(polygon,pen,QBrush(Qt.BrushStyle.NoBrush))
                item.setZValue(0.5)
                detail = '신뢰도 정보 없음' if word.confidence is None else f'OCR 최소 글자 신뢰도 {word.confidence*100:.0f}/100'
                item.setToolTip(f'원본 확인 권장 · {detail}\n정답 확률이 아닌 참고 표시입니다. 표시가 없는 단어도 틀릴 수 있습니다.')
                self.review_marks.append(item)

    def rebuild_review_navigation(self):
        # Rebuild only when OCR words change, never on each navigation click.
        self.review_indices = tuple(sorted((i for i,w in enumerate(self.words) if needs_review(w)),
                                           key=lambda i: (self.words[i].line, self.words[i].order)))
        self.restore_review_position(None)

    def restore_review_position(self, position):
        # Restoring a page must keep its saved scroll/zoom and copy selection.
        if self.review_highlight is not None:
            self.scene().removeItem(self.review_highlight)
            self.review_highlight = None
        self.review_position = position if type(position) is int and 0 <= position < len(self.review_indices) else None
        if self.review_position is not None:
            index = self.review_indices[self.review_position]
            pen = QPen(QColor('#d97706'), 3, Qt.PenStyle.SolidLine)
            pen.setCosmetic(True)
            self.review_highlight = self.scene().addPolygon(self.polygons[index], pen, QBrush(QColor(245,158,11,35)))
            self.review_highlight.setZValue(3)
            self.review_highlight.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
            self.review_highlight.setToolTip('현재 검토 위치 · 주황 실선\n복사 선택과 별개입니다. 이 단어를 더블클릭하면 원본을 복사합니다.')
        self.review_changed.emit()

    def navigate_review(self, direction):
        if direction not in (-1, 1):
            raise ValueError('Review direction must be -1 or 1')
        if not self.review_indices:
            return None
        position = (0 if direction == 1 else len(self.review_indices)-1) if self.review_position is None else self.review_position+direction
        if not 0 <= position < len(self.review_indices):
            return None
        self.restore_review_position(position)
        index = self.review_indices[position]
        self.centerOn(self.polygons[index].boundingRect().center())
        return index

    def set_uncertain_visible(self, visible):
        self.show_uncertain = visible
        self.refresh_review_marks()

    def set_region_mode(self, enabled):
        self.region_mode = enabled
        self.origin = None
        if self.rubber is not None:
            self.scene().removeItem(self.rubber)
            self.rubber = None
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)

    def word_at(self, position):
        for index, polygon in enumerate(self.polygons):
            if polygon.containsPoint(position, Qt.FillRule.OddEvenFill):
                return index
        return None

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = None
            if self.region_mode:
                event.accept()
                return
            index = self.word_at(self.mapToScene(event.position().toPoint()))
            if index is not None:
                self.select([index])
                self.copy_requested.emit(self.words[index].text)
            event.accept()
        else:
            super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.position().toPoint()
            self.dragged = False
            self.setFocus()
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            if (event.position().toPoint() - self.origin).manhattanLength() < QApplication.startDragDistance() and not self.dragged:
                return
            self.dragged = True
            rect = QRectF(self.mapToScene(self.origin), self.mapToScene(event.position().toPoint())).normalized()
            if self.rubber is None:
                self.rubber = self.scene().addRect(rect, QPen(QColor('#2563eb')), QBrush(QColor(37, 99, 235, 20)))
                self.rubber.setZValue(2)
            else:
                self.rubber.setRect(rect)
            selection = QPolygonF(rect)
            if not self.region_mode:
                self.select([i for i, polygon in enumerate(self.polygons) if polygon.intersects(selection)])
            event.accept()
        else:
            if self.region_mode:
                self.viewport().setCursor(Qt.CursorShape.CrossCursor)
                event.accept()
                return
            index = self.word_at(self.mapToScene(event.position().toPoint()))
            self.viewport().setCursor(Qt.CursorShape.IBeamCursor if index is not None else Qt.CursorShape.ArrowCursor)
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            region = None
            if self.region_mode and self.origin is not None and self.dragged:
                region = QRectF(self.mapToScene(self.origin), self.mapToScene(event.position().toPoint())).normalized().intersected(self.sceneRect())
            if self.origin is not None and not self.dragged and not self.region_mode:
                index = self.word_at(self.mapToScene(event.position().toPoint()))
                self.select([] if index is None else [index])
            self.origin = None
            if self.rubber is not None:
                self.scene().removeItem(self.rubber)
                self.rubber = None
            if region is not None:
                self.region_selected.emit((region.left(), region.top(), region.right(), region.bottom()))
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def fit_page(self):
        if not self.scene().sceneRect().isEmpty():
            self.fitInView(self.scene().sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)
            self.zoom_changed.emit(round(self.transform().m11() * 100))

    def zoom(self, factor):
        current = self.transform().m11()
        target = min(5.0, max(0.1, current * factor))
        self.scale(target / current, target / current)
        self.zoom_changed.emit(round(target * 100))

    def wheelEvent(self, event):
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom(1.2 if event.angleDelta().y() > 0 else 1 / 1.2)
            event.accept()
        else:
            super().wheelEvent(event)

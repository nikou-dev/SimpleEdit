import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QMenu, QWidget

from modules.ui.thumbnails import Thumbnails

MARGIN = 14  # room for the playhead handle and the first label
RULER = 28
TRACK = 72
LABEL_GAP = 80
# Seconds between labels, and into how many parts the dots divide that.
STEPS = ((1, 4), (2, 4), (5, 5), (10, 5), (15, 3), (30, 3), (60, 4), (120, 4), (300, 5),
         (600, 5), (1800, 3), (3600, 4), (7200, 4), (21600, 6))


def ruler_step(pixels_per_second):
    """The closest label spacing that keeps the labels readable."""
    return next((step for step in STEPS if step[0] * pixels_per_second >= LABEL_GAP), STEPS[-1])


def label(seconds):
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}"


class Timeline(QWidget):
    seek = Signal(int)
    split = Signal(int)
    toggle = Signal(list)
    selection_changed = Signal()

    def __init__(self, path):
        super().__init__()
        self.setFixedHeight(RULER + TRACK + 4)
        self.setAccessibleName("Timeline")
        self.cuts = None
        self.pos = 0
        self.selected = set()  # start times of the pieces picked with Ctrl+click
        self.thumbnails = Thumbnails(path, round(TRACK * self.devicePixelRatioF()), self)
        self.thumbnails.loaded.connect(self.thumbnail_loaded)
        # Waits until resizing the window is over.
        self.resized = QTimer(self, singleShot=True, interval=300)
        self.resized.timeout.connect(self.load_thumbnails)

    def set_cuts(self, cuts):
        self.cuts = cuts
        self.thumbnails.load([0])  # the first one tells how wide they are

    def thumbnail_loaded(self):
        if len(self.thumbnails.pictures) == 1:
            self.load_thumbnails()
        self.update()

    def load_thumbnails(self):
        if self.thumbnails.pictures:
            self.thumbnails.load([time for _, time in self.slots()])

    def slots(self):
        """The left edge of every picture along the timeline, and the time in the middle of its visible part."""
        width = self.picture_width()
        end = self.width() - MARGIN
        lefts = [MARGIN + i * width for i in range(math.ceil((end - MARGIN) / width))]
        return [(left, self.time_at((left + min(left + width, end)) / 2)) for left in lefts]

    def picture_width(self):
        picture = next(iter(self.thumbnails.pictures.values()))
        return max(TRACK * picture.width() / picture.height(), 20)

    def resizeEvent(self, _):
        self.resized.start()

    def duration(self):
        return self.cuts.pieces[-1][1]

    def targets(self):
        """Positions of the selected pieces, or else of the one under the playhead."""
        return sorted(self.selected) or [self.pos]

    def scale(self):
        """Pixels per millisecond."""
        return (self.width() - 2 * MARGIN) / self.duration()

    def time_at(self, x):
        return max(0, min(int((x - MARGIN) / self.scale()), self.duration() - 1))

    def paintEvent(self, _):
        if not self.cuts:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        self.paint_ruler(painter)
        self.paint_pieces(painter)
        self.paint_playhead(painter)

    def paint_ruler(self, painter):
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        step, parts = ruler_step(self.scale() * 1000)
        for i in range(self.duration() * parts // (step * 1000) + 1):
            x = MARGIN + i * step * 1000 / parts * self.scale()
            if i % parts == 0:
                painter.setPen(QColor("#b4b4c0"))
                text = label(i // parts * step)
                # A label at the very end shifts left to stay inside.
                x = min(x, self.width() - painter.fontMetrics().horizontalAdvance(text) / 2 - 1)
                painter.drawText(QRectF(x - 40, 0, 80, 16), Qt.AlignCenter, text)
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor("#6c6c78"))
                painter.drawEllipse(QPointF(x, 8), 1.5, 1.5)

    def paint_pieces(self, painter):
        scale = self.scale()
        highlighted = [self.cuts.at(pos) for pos in self.targets()]
        painter.setBrush(Qt.NoBrush)
        if self.thumbnails.pictures:
            slots, width = self.slots(), self.picture_width()
        for piece in self.cuts.pieces:
            start, end, keep = piece
            rect = QRectF(MARGIN + start * scale + 1, RULER, max((end - start) * scale - 2, 1), TRACK)
            painter.fillRect(rect, QColor("#3d7eff" if keep else "#3a3a3a"))
            if self.thumbnails.pictures:
                painter.save()
                painter.setClipRect(rect)
                for x, time in slots:
                    if x < rect.right() and x + width > rect.left():
                        picture = self.thumbnails.nearest(time)
                        painter.drawPixmap(QRectF(x, RULER, width, TRACK), picture, QRectF(picture.rect()))
                painter.restore()
                if not keep:
                    painter.fillRect(rect, QColor(30, 30, 30, 215))
            if not keep and rect.width() > 60:
                painter.setPen(QColor("#cccccc"))
                painter.drawText(rect, Qt.AlignCenter, "removed")
            painter.setPen(QPen(QColor("#ffd54a" if piece in highlighted else "#3d7eff" if keep else "#555555"), 2))
            painter.drawRect(rect.adjusted(1, 1, -1, -1))

    def paint_playhead(self, painter):
        x = MARGIN + self.pos * self.scale()
        painter.setPen(Qt.NoPen)
        # A dark edge keeps the line visible on bright pictures.
        painter.fillRect(QRectF(x - 2, RULER, 4, self.height() - RULER), QColor(0, 0, 0, 160))
        painter.setBrush(QColor("white"))
        painter.drawPolygon([QPointF(x - 6, RULER - 12), QPointF(x + 6, RULER - 12), QPointF(x + 6, RULER - 5),
                             QPointF(x, RULER), QPointF(x - 6, RULER - 5)])
        painter.drawRect(QRectF(x - 1, RULER - 3, 2, self.height() - RULER + 3))

    def mousePressEvent(self, event):
        if not self.cuts or event.button() != Qt.LeftButton:
            return
        if event.modifiers() & Qt.ControlModifier:
            # The piece under the playhead already looks selected, so it is part of the selection.
            self.selected = self.selected or {self.cuts.at(self.pos)[0]}
            clicked = self.cuts.at(self.time_at(event.position().x()))[0]
            if clicked in self.selected and len(self.selected) > 1:
                self.selected.remove(clicked)
            else:
                self.selected.add(clicked)
        else:
            self.selected.clear()
            self.seek.emit(self.time_at(event.position().x()))
        self.selection_changed.emit()

    def mouseMoveEvent(self, event):
        if self.cuts and event.buttons() & Qt.LeftButton and not event.modifiers() & Qt.ControlModifier:
            self.seek.emit(self.time_at(event.position().x()))

    def contextMenuEvent(self, event):
        if not self.cuts:
            return
        clicked = self.time_at(event.pos().x())
        # On a selected piece the menu is for the whole selection.
        targets = self.targets() if self.cuts.at(clicked)[0] in self.selected else [clicked]
        menu = QMenu(self)
        menu.addAction("Split", lambda: self.split.emit(self.pos))
        menu.addAction("Split here", lambda: self.split.emit(clicked))
        menu.addSeparator()
        menu.addAction("Delete" if self.cuts.any_kept(targets) else "Restore", lambda: self.toggle.emit(targets))
        menu.exec(event.globalPos())
        menu.deleteLater()

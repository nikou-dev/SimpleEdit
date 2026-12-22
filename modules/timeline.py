from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QMenu, QWidget

MARGIN = 14  # room for the playhead handle and the first label
RULER = 28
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
    toggle = Signal(int)

    def __init__(self):
        super().__init__()
        self.setFixedHeight(RULER + 60)
        self.setAccessibleName("Timeline")
        self.cuts = None
        self.pos = 0

    def duration(self):
        return self.cuts.pieces[-1][1]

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
        current = self.cuts.at(self.pos)
        painter.setBrush(Qt.NoBrush)
        for piece in self.cuts.pieces:
            start, end, keep = piece
            rect = QRectF(MARGIN + start * scale + 1, RULER, max((end - start) * scale - 2, 1),
                          self.height() - RULER - 4)
            painter.fillRect(rect, QColor("#3d7eff" if keep else "#3a3a3a"))
            if not keep and rect.width() > 60:
                painter.setPen(QColor("#aaaaaa"))
                painter.drawText(rect, Qt.AlignCenter, "removed")
            if piece is current:
                painter.setPen(QColor("#ffd54a"))
                painter.drawRect(rect.adjusted(0, 0, -1, -1))

    def paint_playhead(self, painter):
        x = MARGIN + self.pos * self.scale()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("white"))
        painter.drawPolygon([QPointF(x - 6, RULER - 12), QPointF(x + 6, RULER - 12), QPointF(x + 6, RULER - 5),
                             QPointF(x, RULER), QPointF(x - 6, RULER - 5)])
        painter.drawRect(QRectF(x - 1, RULER - 3, 2, self.height() - RULER + 3))

    def mousePressEvent(self, event):
        if self.cuts and event.buttons() & Qt.LeftButton:
            self.seek.emit(self.time_at(event.position().x()))

    mouseMoveEvent = mousePressEvent

    def contextMenuEvent(self, event):
        if not self.cuts:
            return
        clicked = self.time_at(event.pos().x())
        menu = QMenu(self)
        menu.addAction("Split", lambda: self.split.emit(self.pos))
        menu.addAction("Split here", lambda: self.split.emit(clicked))
        menu.addSeparator()
        menu.addAction("Delete" if self.cuts.at(clicked)[2] else "Restore", lambda: self.toggle.emit(clicked))
        menu.exec(event.globalPos())
        menu.deleteLater()

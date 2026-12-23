from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QProgressBar, QVBoxLayout

LINE = 6
RADIUS = 18


def outline(rect):
    """A rounded rectangle that starts at the top center and goes clockwise."""
    size = QSize(2 * RADIUS, 2 * RADIUS)
    corner = QRectF(QPointF(), size)
    path = QPainterPath(QPointF(rect.center().x(), rect.top()))
    for angle, move, point in ((90, corner.moveTopRight, rect.topRight()),
                               (0, corner.moveBottomRight, rect.bottomRight()),
                               (-90, corner.moveBottomLeft, rect.bottomLeft()),
                               (180, corner.moveTopLeft, rect.topLeft())):
        move(point)
        path.arcTo(corner, angle, -90)
    path.closeSubpath()
    return path


class FrameProgress(QProgressBar):
    """The frame being exported, with the progress as a line around it."""

    def __init__(self, size):
        super().__init__()
        self.setFixedSize(size)
        self.picture = None

    def show_picture(self, picture):
        self.picture = picture
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        area = QRectF(self.rect())
        path = outline(area.adjusted(LINE / 2, LINE / 2, -LINE / 2, -LINE / 2))
        painter.save()
        painter.setClipPath(path)
        painter.fillRect(area, Qt.black)
        if self.picture:
            painter.drawPixmap(area, self.picture, QRectF(self.picture.rect()))
        painter.fillRect(area, QColor(0, 0, 0, 130))
        painter.restore()

        part = self.value() / max(self.maximum(), 1)
        painter.setPen(QPen(QColor("#55555f"), LINE))
        painter.drawPath(path)
        if part > 0:
            pen = QPen(Qt.white, LINE, Qt.SolidLine, Qt.FlatCap)
            length = path.length() / LINE  # dashes are measured in line widths
            pen.setDashPattern([length * part, length + 1])
            painter.setPen(pen)
            painter.drawPath(path)
        font = self.font()
        font.setPixelSize(32)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(Qt.white)
        painter.drawText(area, Qt.AlignCenter, f"{int(part * 100)}%")


class ExportProgress(QDialog):
    def __init__(self, size, total, parent):
        super().__init__(parent)
        self.setWindowTitle("Exporting")
        self.setWindowModality(Qt.WindowModal)
        self.canceled = False
        self.bar = FrameProgress(size)
        self.bar.setMaximum(total)
        buttons = QDialogButtonBox(QDialogButtonBox.Cancel)
        buttons.setCenterButtons(True)
        buttons.rejected.connect(self.reject)
        title = QLabel("Exporting", alignment=Qt.AlignCenter)
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(14)
        layout.addWidget(title)
        layout.addWidget(self.bar, 0, Qt.AlignCenter)
        layout.addWidget(buttons)
        self.setFixedSize(self.sizeHint())

    def reject(self):
        """Cancel, Esc and closing the window all end up here."""
        self.canceled = True
        super().reject()

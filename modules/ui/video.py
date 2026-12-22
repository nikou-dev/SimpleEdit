from PySide6.QtCore import QRect, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QWidget

GLOW_EVERY = 80  # ms between updates of the glow
SPOTS = 10  # colors along a side of the video; fewer means more blur


class Video(QWidget):
    """The video, with a glow of its border colors in the space around it."""

    def __init__(self):
        super().__init__()
        self.ambient = False
        self.frame = None  # the one the glow was made from
        self.glow = []  # the colors of the two sides that have space next to them
        self.output = QVideoWidget(self)
        self.sink = self.output.videoSink()
        self.sink.videoSizeChanged.connect(self.place)
        self.timer = QTimer(self, interval=GLOW_EVERY)
        self.timer.timeout.connect(self.update_glow)

    def set_ambient(self, ambient):
        self.ambient = ambient
        self.clear()
        if ambient:
            self.timer.start()
        else:
            self.timer.stop()

    def clear(self):
        self.frame = None
        self.glow = []
        self.update()

    def resizeEvent(self, _):
        self.place()

    def place(self):
        """Give the video all the space that fits its shape."""
        size = self.sink.videoSize()
        area = self.rect()
        if not size.isEmpty():
            area.setSize(size.scaled(self.size(), Qt.KeepAspectRatio))
            area.moveCenter(self.rect().center())
        if (area.left() > 0) != (self.output.x() > 0):
            self.clear()  # the space is at other sides now
        self.output.setGeometry(area)
        self.update()

    def spaces(self):
        """The empty areas next to the video: left and right, or above and below."""
        video, width, height = self.output.geometry(), self.width(), self.height()
        if video.left() > 0:
            return [QRect(0, 0, video.left(), height),
                    QRect(video.right() + 1, 0, width - video.right() - 1, height)]
        return [QRect(0, 0, width, video.top()),
                QRect(0, video.bottom() + 1, width, height - video.bottom() - 1)]

    def update_glow(self):
        if not self.isVisible() or self.spaces()[0].isEmpty():
            return
        frame = self.sink.videoFrame()
        if not frame.isValid() or frame == self.frame:
            return
        self.frame = frame
        image = frame.toImage()
        if image.isNull():
            return
        # The fast step first, because averaging every pixel of a 4K frame takes long.
        small = image.scaled(160, 160).scaled(SPOTS, SPOTS, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        last = SPOTS - 1
        if self.output.x() > 0:
            self.glow = [small.copy(0, 0, 1, SPOTS), small.copy(last, 0, 1, SPOTS)]
        else:
            self.glow = [small.copy(0, 0, SPOTS, 1), small.copy(0, last, SPOTS, 1)]
        self.update()

    def paintEvent(self, _):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.black)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        for i, (space, colors) in enumerate(zip(self.spaces(), self.glow)):
            painter.drawImage(space, colors)
            # Fades out away from the video.
            start, end = ((space.topLeft(), space.topRight()) if self.output.x() > 0
                          else (space.topLeft(), space.bottomLeft()))
            fade = QLinearGradient(start, end)
            fade.setColorAt(1 - i, QColor(0, 0, 0, 90))
            fade.setColorAt(i, QColor(0, 0, 0, 235))
            painter.fillRect(space, fade)

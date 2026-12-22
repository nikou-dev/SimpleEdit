import shutil

from PySide6.QtCore import QObject, QProcess, Signal
from PySide6.QtGui import QPixmap

from modules.core.ffmpeg import thumbnail_args


class Thumbnails(QObject):
    """Loads frames of the video one at a time in the background."""
    loaded = Signal()

    def __init__(self, path, height, parent):
        super().__init__(parent)
        self.path = path
        self.height = height
        self.pictures = {}  # time in ms -> QPixmap
        self.tried = set()
        self.queue = []
        self.current = None
        self.ffmpeg = shutil.which("ffmpeg")
        self.process = QProcess(self)
        self.process.finished.connect(self.finished)

    def load(self, times):
        """Replaces what was still waiting to load."""
        self.queue = [time for time in times if time not in self.tried]
        self.next()

    def next(self):
        if self.ffmpeg and self.queue and self.process.state() == QProcess.NotRunning:
            self.current = self.queue.pop(0)
            self.tried.add(self.current)
            self.process.start(self.ffmpeg, thumbnail_args(self.path, self.current, self.height))

    def finished(self):
        picture = QPixmap()
        if picture.loadFromData(self.process.readAllStandardOutput()):
            self.pictures[self.current] = picture
            self.loaded.emit()
        self.next()

    def nearest(self, time):
        return self.pictures[min(self.pictures, key=lambda loaded: abs(loaded - time))]

    def stop(self):
        self.queue = []
        self.process.kill()
        self.process.waitForFinished(1000)

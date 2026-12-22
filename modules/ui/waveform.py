from array import array

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from modules.core.ffmpeg import AUDIO_RATE, find_ffmpeg, audio_args

STEP = 10  # ms that share one level
SAMPLES = AUDIO_RATE * STEP // 1000
CHUNK = 500_000  # bytes to handle at once, so that the window stays responsive


def level(samples):
    """How loud these 16-bit samples get, from 0 to 255. The root makes quiet speech visible too."""
    return round((max(max(samples), -min(samples)) / 32768) ** 0.5 * 255)


class Waveform(QObject):
    """Reads how loud the video is over time, in the background."""
    loaded = Signal()

    def __init__(self, path, parent):
        super().__init__(parent)
        self.path = path
        self.levels = bytearray()
        self.rest = b""
        self.process = QProcess(self)
        self.process.readyReadStandardOutput.connect(self.read)

    def load(self):
        self.stop()
        self.levels.clear()
        self.rest = b""
        if ffmpeg := find_ffmpeg():
            self.process.start(ffmpeg, audio_args(self.path))

    def read(self):
        samples = array("h")
        data = self.rest + bytes(self.process.read(CHUNK))
        whole = len(data) - len(data) % (SAMPLES * samples.itemsize)
        self.rest = data[whole:]
        samples.frombytes(data[:whole])
        self.levels.extend(level(samples[i:i + SAMPLES]) for i in range(0, len(samples), SAMPLES))
        self.loaded.emit()
        if self.process.bytesAvailable():
            QTimer.singleShot(0, self.read)

    def loudest(self, start, end):
        """The highest level between two positions in the video."""
        first = int(start / STEP)
        return max(self.levels[first:max(int(end / STEP), first + 1)], default=0)

    def stop(self):
        self.process.kill()
        self.process.waitForFinished(1000)

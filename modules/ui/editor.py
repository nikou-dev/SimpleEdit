import os
import shutil
from pathlib import Path

from PySide6.QtCore import QProcess, Qt, QUrl
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox, QProgressDialog, QVBoxLayout, QWidget

from modules.core.cuts import Cuts
from modules.core.ffmpeg import ffmpeg_args
from modules.ui.settings import SettingsDialog, load_keys
from modules.ui.timeline import Timeline
from modules.ui.toolbar import Toolbar


def timecode(ms):
    return f"{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


class Editor(QWidget):
    def __init__(self, path):
        super().__init__()
        self.path = Path(path)
        self.cuts = None
        self.setWindowTitle(f"{self.path.name} - SimpleEdit")
        self.resize(1000, 700)

        video = QVideoWidget()
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(video)
        self.timeline = Timeline(self.path)

        actions = {
            "Play / Pause": self.play_pause,
            "Trim start": lambda: self.edit(self.cuts.trim, self.player.position(), True),
            "Trim end": lambda: self.edit(self.cuts.trim, self.player.position(), False),
            "Split": lambda: self.edit(self.cuts.split, self.player.position()),
            "Remove / Restore": lambda: self.edit(self.cuts.toggle, *self.timeline.targets()),
            "Export": self.export,
            "Undo": self.undo,
            "Redo": self.redo,
            "Previous clip": self.previous_clip,
            "Next clip": lambda: self.player.setPosition(self.cuts.next_clip(self.player.position())),
            "Back one frame": lambda: self.step(-self.frame_ms()),
            "Forward one frame": lambda: self.step(self.frame_ms()),
            "Back one second": lambda: self.step(-1000),
            "Forward one second": lambda: self.step(1000),
            "Settings": self.open_settings,
        }
        self.shortcuts = {}
        for name, action in actions.items():
            self.shortcuts[name] = QShortcut(self)
            self.shortcuts[name].activated.connect(action)

        for name in ("Play / Pause", "Trim start", "Trim end", "Split", "Remove / Restore", "Export", "Settings"):
            self.shortcuts[name].setAutoRepeat(False)

        self.toolbar = Toolbar(actions)
        self.buttons = self.toolbar.buttons
        self.time = self.toolbar.time
        self.result = QLabel()
        self.result.setStyleSheet("color: #8a8a96;")
        self.set_enabled(False)
        self.keys = load_keys()
        self.apply_keys()

        layout = QVBoxLayout(self)
        layout.addWidget(video, 1)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.timeline)
        layout.addWidget(self.result, alignment=Qt.AlignRight)

        self.timeline.seek.connect(self.player.setPosition)
        self.timeline.split.connect(lambda pos: self.edit(self.cuts.split, pos))
        self.timeline.toggle.connect(lambda targets: self.edit(self.cuts.toggle, *targets))
        self.timeline.selection_changed.connect(lambda: self.moved(self.player.position()))
        self.player.durationChanged.connect(self.loaded)
        self.player.positionChanged.connect(self.moved)
        self.player.playingChanged.connect(
            lambda playing: self.toolbar.set_icon("Play / Pause", "pause" if playing else "play"))
        self.player.errorOccurred.connect(
            lambda _, message: QMessageBox.critical(self, "SimpleEdit", f"Can't play this video:\n{message}"))
        self.player.setSource(QUrl.fromLocalFile(str(self.path.resolve())))
        self.player.pause()  # shows the first frame

    def closeEvent(self, event):
        self.timeline.thumbnails.stop()
        super().closeEvent(event)

    def set_enabled(self, enabled):
        """Everything but Settings needs a loaded video."""
        for name, control in [*self.shortcuts.items(), *self.buttons.items()]:
            control.setEnabled(enabled or name == "Settings")

    def apply_keys(self):
        for name, key in self.keys.items():
            self.shortcuts[name].setKey(QKeySequence(key))
        self.toolbar.show_keys(self.keys)

    def open_settings(self):
        dialog = SettingsDialog(self.keys, self)
        if dialog.exec():
            self.keys = dialog.keys()
            self.apply_keys()

    def loaded(self, duration):
        if duration > 0 and not self.cuts:
            self.cuts = Cuts(duration)
            self.timeline.set_cuts(self.cuts)
            self.set_enabled(True)
            self.moved(0)

    def moved(self, pos):
        if not self.cuts:
            return
        if self.player.isPlaying() and not self.cuts.at(pos)[2]:
            following = [start for start, _ in self.cuts.kept() if start > pos]
            if following:
                self.player.setPosition(following[0])
            else:
                self.player.pause()
                self.player.setPosition(self.cuts.next_clip(pos))  # back from the overshoot to the end
        self.timeline.pos = pos
        self.timeline.update()
        self.toolbar.set_icon("Remove / Restore", "delete" if self.cuts.any_kept(self.timeline.targets()) else "restore")
        self.buttons["Undo"].setEnabled(bool(self.cuts.undos))
        self.buttons["Redo"].setEnabled(bool(self.cuts.redos))
        length = sum(end - start for start, end in self.cuts.kept())
        self.time.setText(f"{timecode(pos)} / {timecode(self.cuts.pieces[-1][1])}")
        self.result.setText(f"Result: {timecode(length)}")

    def edit(self, change, *args):
        self.cuts.apply(change, *args)
        self.changed()

    def changed(self):
        self.timeline.selected.clear()
        self.moved(self.player.position())

    def undo(self):
        self.cuts.undo()
        self.changed()

    def redo(self):
        self.cuts.redo()
        self.changed()

    def frame_ms(self):
        return round(1000 / (self.player.metaData().value(QMediaMetaData.Key.VideoFrameRate) or 30))

    def step(self, ms):
        self.player.pause()
        self.player.setPosition(max(0, min(self.player.position() + ms, self.cuts.pieces[-1][1] - 1)))

    def previous_clip(self):
        # While playing, a second press shortly after the first still reaches the clip before.
        margin = 500 if self.player.isPlaying() else 0
        self.player.setPosition(self.cuts.previous_clip(self.player.position() - margin))

    def play_pause(self):
        if self.player.isPlaying():
            self.player.pause()
            return
        kept = self.cuts.kept()
        if not kept:
            return
        if self.player.position() >= kept[-1][1] - 1:
            self.player.setPosition(kept[0][0])
        self.player.play()

    def export(self):
        self.player.pause()
        ranges = self.cuts.kept()
        if not ranges:
            QMessageBox.warning(self, "SimpleEdit", "Everything is removed, so there is nothing to export.")
            return
        ffmpeg = shutil.which("ffmpeg")
        if not ffmpeg:
            QMessageBox.critical(self, "SimpleEdit", "ffmpeg was not found on PATH.")
            return
        name, _ = QFileDialog.getSaveFileName(
            self, "Export", str(self.path.with_name(self.path.stem + "_edit.mp4")), "MP4 video (*.mp4)")
        if not name:
            return
        output = Path(name)
        if output.exists() and output.samefile(self.path):
            QMessageBox.warning(self, "SimpleEdit", "Pick another name: this would overwrite the original.")
            return

        # Encode next to the target and swap at the end, so a failed export never destroys a file.
        part = output.with_name(f"{output.stem}.part{output.suffix}")
        total = sum(end - start for start, end in ranges)
        progress = QProgressDialog("Exporting...", "Cancel", 0, total, self)
        progress.setWindowTitle("Saving - SimpleEdit")
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setValue(0)
        process = QProcess(self)

        def read_progress():
            for line in bytes(process.readAllStandardOutput()).decode().splitlines():
                key, _, value = line.partition("=")
                if key == "out_time_us" and value.isdigit():
                    progress.setValue(min(int(value) // 1000, total))

        def finished(code, status):
            canceled = progress.wasCanceled()
            progress.close()
            error = bytes(process.readAllStandardError()).decode(errors="replace")[-1500:]
            process.deleteLater()
            try:
                if not canceled and code == 0 and status == QProcess.NormalExit:
                    os.replace(part, output)
                    QMessageBox.information(self, "SimpleEdit", f"Saved {output}")
                    return
                part.unlink(missing_ok=True)
            except OSError as problem:
                error = str(problem)
            if not canceled:
                QMessageBox.critical(self, "SimpleEdit", f"Export failed:\n{error}")

        process.readyReadStandardOutput.connect(read_progress)
        process.finished.connect(finished)
        progress.canceled.connect(process.kill)
        process.start(ffmpeg, ffmpeg_args(self.path, ranges, len(self.player.audioTracks()), part))

import os
from pathlib import Path

from PySide6.QtCore import QFile, QProcess, Qt, QUrl
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QFileDialog, QLabel, QMessageBox, QProgressDialog, QVBoxLayout, QWidget

from modules.core.cuts import Cuts
from modules.core.ffmpeg import ffmpeg_args, find_ffmpeg
from modules.ui.settings import SettingsDialog, load_keys, load_theme
from modules.ui.theme import color, set_theme
from modules.ui.timeline import Timeline
from modules.ui.toolbar import Toolbar


def timecode(ms):
    return f"{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


class Editor(QWidget):
    def __init__(self, path):
        super().__init__()
        self.path = Path(path)
        self.cuts = None
        self.last = 0  # the latest position, to notice when playback runs out of a clip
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
            "Show / Hide removed": self.toggle_hidden,
            "Export": self.export,
            "Undo": self.undo,
            "Redo": self.redo,
            "Previous clip": self.previous_clip,
            "Next clip": lambda: self.go(self.cuts.next_clip(self.player.position())),
            "Back one frame": lambda: self.step(-self.frame_ms()),
            "Forward one frame": lambda: self.step(self.frame_ms()),
            "Back one second": lambda: self.step(-1000),
            "Forward one second": lambda: self.step(1000),
            "Settings": self.open_settings,
        }
        self.shortcuts = {}
        for name, action in actions.items():
            self.shortcuts[name] = QShortcut(self)
            self.shortcuts[name].activated.connect(lambda action=action: self.timeline.busy() or action())

        for name in ("Play / Pause", "Trim start", "Trim end", "Split", "Remove / Restore",
                     "Show / Hide removed", "Export", "Settings"):
            self.shortcuts[name].setAutoRepeat(False)

        self.toolbar = Toolbar(actions)
        self.buttons = self.toolbar.buttons
        self.time = self.toolbar.time
        self.result = QLabel()
        self.set_enabled(False)
        self.keys = load_keys()
        self.apply_keys()
        self.apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)

        layout = QVBoxLayout(self)
        layout.addWidget(video, 1)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.timeline)
        layout.addWidget(self.result, alignment=Qt.AlignRight)

        self.timeline.seek.connect(self.go)
        self.timeline.split.connect(lambda pos: self.edit(self.cuts.split, pos))
        self.timeline.toggle.connect(lambda targets: self.edit(self.cuts.toggle, *targets))
        self.timeline.edge_dragged.connect(self.show_edge)
        self.timeline.edge_moved.connect(self.move_edge)
        self.timeline.moved.connect(lambda *places: self.edit(self.cuts.move, *places))
        self.timeline.merge.connect(lambda targets: self.edit(self.cuts.merge, *targets))
        self.timeline.selection_changed.connect(lambda: self.moved(self.player.position()))
        self.player.durationChanged.connect(self.loaded)
        self.player.positionChanged.connect(self.moved)
        self.player.mediaStatusChanged.connect(self.ended)
        self.player.playingChanged.connect(
            lambda playing: self.toolbar.set_icon("Play / Pause", "pause" if playing else "play"))
        self.player.errorOccurred.connect(
            lambda _, message: QMessageBox.critical(self, "SimpleEdit", f"Can't play this video:\n{message}"))
        self.open_video()

    def open_video(self):
        self.player.setSource(QUrl.fromLocalFile(str(self.path.resolve())))
        self.player.pause()  # shows the first frame

    def closeEvent(self, event):
        self.timeline.stop()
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
        dialog = SettingsDialog(self.keys, load_theme(), self)
        if dialog.exec():
            self.keys = dialog.keys()
            self.apply_keys()
            set_theme(dialog.theme.currentText())

    def apply_theme(self):
        """Also runs when Windows switches between light and dark."""
        self.toolbar.apply_theme()
        self.result.setStyleSheet(f"color: {color('faint text').name()};")
        self.timeline.update()

    def loaded(self, duration):
        if duration > 0 and not self.cuts:
            self.cuts = Cuts(duration)
            self.timeline.set_cuts(self.cuts)
            self.timeline.show_audio(bool(self.player.audioTracks()))
            self.set_enabled(True)
            self.moved(0)

    def moved(self, pos):
        if not self.cuts:
            return
        if self.player.isPlaying():
            following = self.cuts.play_on(self.last, pos)
            if following is None:
                self.player.pause()
                self.go(self.end())  # back from the overshoot
                return
            if following != pos:
                self.go(following)
                return
        self.last = pos
        if not self.timeline.edge:  # then the playhead stays, for the side to snap to
            self.timeline.pos = pos
        self.timeline.update()
        self.toolbar.set_icon("Show / Hide removed", "show-removed" if self.cuts.hide else "hide-removed")
        self.toolbar.set_icon("Remove / Restore", "delete" if self.cuts.kept_indexes(self.timeline.targets()) else "restore")
        self.buttons["Undo"].setEnabled(bool(self.cuts.undos))
        self.buttons["Redo"].setEnabled(bool(self.cuts.redos))
        length = sum(end - start for start, end in self.cuts.kept())
        self.time.setText(f"{timecode(self.cuts.time(pos))} / {timecode(self.cuts.total())}")
        self.result.setText(f"Result: {timecode(length)}")

    def go(self, pos):
        self.last = pos
        self.player.setPosition(pos)
        self.moved(pos)

    def ended(self, status):
        """The video file is over, but after rearranging that may not be the last clip."""
        if status == QMediaPlayer.EndOfMedia and self.cuts:
            # When moved() already went on to the next clip, only playing has to resume.
            at_end = any(start <= self.last < end == self.cuts.duration for start, end in self.cuts.kept())
            following = self.cuts.play_on(self.last, self.cuts.duration) if at_end else self.last
            if following is not None:
                self.go(following)
                self.player.play()

    def end(self):
        """The last moment that is kept, or where the player is if nothing is."""
        kept = self.cuts.kept()
        return kept[-1][1] - 1 if kept else self.player.position()

    def show_edge(self, pos):
        self.player.pause()
        self.go(pos)

    def edit(self, change, *args):
        self.cuts.apply(change, *args)
        self.changed()

    def changed(self):
        self.timeline.selected.clear()
        pos = self.player.position()
        visible = self.cuts.pos(self.cuts.time(pos))
        if self.cuts.at(pos) != self.cuts.at(visible):
            self.go(visible)  # its clip was just hidden
        self.moved(self.player.position())
        self.timeline.resized.start()  # with clips hidden, the others get more room and show other frames

    def move_edge(self, *edge):
        self.player.setPosition(self.timeline.pos)  # back from the preview of the side
        self.edit(self.cuts.move_edge, *edge)

    def toggle_hidden(self):
        self.timeline.slide()
        self.cuts.hide = not self.cuts.hide
        self.changed()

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
        self.go(self.cuts.pos(self.cuts.time(self.player.position()) + ms))

    def previous_clip(self):
        # While playing, a second press shortly after the first still reaches the clip before.
        margin = 500 if self.player.isPlaying() else 0
        self.go(self.cuts.previous_clip(self.player.position(), margin))

    def play_pause(self):
        if self.player.isPlaying():
            self.player.pause()
            return
        kept = self.cuts.kept()
        if not kept:
            return
        if self.cuts.time(self.player.position()) >= self.cuts.time(self.end()):
            self.go(kept[0][0])
        self.player.play()

    def ask_overwrite(self):
        """True to overwrite the original, False for a new clip, None when canceled."""
        box = QMessageBox(QMessageBox.Question, "Export - SimpleEdit", "How do you want to save your edit?",
                          QMessageBox.Cancel, self)
        overwrite = box.addButton("Overwrite original", QMessageBox.DestructiveRole)
        new = box.addButton("Export as new clip", QMessageBox.AcceptRole)
        box.setDefaultButton(new)
        if self.path.suffix.lower() == ".webm":
            overwrite.setEnabled(False)
            box.setInformativeText("WebM videos can't be overwritten, only exported as a new MP4.")
        else:
            box.setInformativeText(f"Overwriting replaces {self.path.name} and moves the original to the Recycle Bin.")
        box.exec()
        return {overwrite: True, new: False}.get(box.clickedButton())

    def replace_original(self, part):
        """Swap in the finished export and open it. The original has to be closed for that."""
        self.timeline.stop()
        self.player.setSource(QUrl())
        try:
            if not QFile.moveToTrash(str(self.path)):
                part.unlink(missing_ok=True)
                raise OSError(f"{self.path.name} could not be moved to the Recycle Bin, so it was not changed. "
                              "Another program may be using it.")
            os.replace(part, self.path)
            self.cuts = None
            self.timeline.clear()
            self.set_enabled(False)
        finally:
            self.open_video()

    def export(self):
        self.player.pause()
        ranges = self.cuts.kept()
        if not ranges:
            QMessageBox.warning(self, "SimpleEdit", "Everything is removed, so there is nothing to export.")
            return
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            QMessageBox.critical(self, "SimpleEdit", "ffmpeg was not found.")
            return
        overwrite = self.ask_overwrite()
        if overwrite is None:
            return
        output = self.path
        if not overwrite:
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
                    if overwrite:
                        self.replace_original(part)
                    else:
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

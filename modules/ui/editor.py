import os
import sys
from pathlib import Path

from PySide6.QtCore import QByteArray, QFile, QFileDevice, QFileInfo, QIODevice, QProcess, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtWidgets import (QApplication, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QMessageBox,
                               QProgressDialog, QToolButton, QVBoxLayout, QWidget)

from modules.core.cuts import Cuts, cut
from modules.core.ffmpeg import ffmpeg_args, find_ffmpeg
from modules.core.update import Updater
from modules.core.version import VERSION
from modules.ui.export_dialog import ExportDialog
from modules.ui.export_progress import ExportProgress
from modules.ui.full_screen import FullScreenBar
from modules.ui.notes_dialog import NotesDialog
from modules.ui.settings import SettingsDialog, load_keys, load_options, read, save
from modules.ui.theme import set_theme, styled, tint_title_bar
from modules.ui.thumbnails import Thumbnails
from modules.ui.timeline import Timeline
from modules.ui.toolbar import UPDATE_STYLE, ExportButton, Toolbar
from modules.ui.video import Video
from modules.ui.volume import Volume

# What still works in full screen, where the timeline is not visible.
PLAYBACK = ("Play / Pause", "Previous clip", "Next clip", "Back one frame", "Forward one frame",
            "Back one second", "Forward one second", "Full screen")
OUT_OF_SYNC = 80  # ms that audio tracks may be apart


def timecode(ms):
    return f"{ms // 60000:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"


def copy_dates(dates, path):
    """Give the file the created and modified dates that were read from another one."""
    file = QFile(str(path))
    if file.open(QIODevice.ReadWrite):
        for kind, date in dates.items():
            file.setFileTime(date, kind)
        file.close()


class Editor(QWidget):
    def __init__(self, path):
        super().__init__()
        self.path = Path(path)
        self.cuts = None
        self.last = 0  # the latest position, to notice when playback runs out of a clip
        self.next_path = None  # another video that was opened meanwhile
        self.options = load_options()
        self.resize(1000, 700)
        self.restoreGeometry(QByteArray.fromBase64(self.options["window"].encode()))

        self.video = Video()
        self.video.set_ambient(self.options["ambient"])
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video.output)
        self.others = []  # the player only plays one audio track, so every other one gets its own
        self.settling = QTimer(self, singleShot=True, interval=400)  # gives them time to follow a jump
        self.timeline = Timeline(self.path)

        actions = {
            "Play / Pause": self.play_pause,
            "Trim start": lambda: self.edit(self.cuts.trim, self.player.position(), True),
            "Trim end": lambda: self.edit(self.cuts.trim, self.player.position(), False),
            "Split": lambda: self.edit(self.cuts.split, self.player.position()),
            "Remove / Restore": lambda: self.edit(self.cuts.toggle, *self.timeline.targets()),
            "Show / Hide removed": self.toggle_hidden,
            "Export": lambda: self.export(),
            "Undo": self.undo,
            "Redo": self.redo,
            "Previous clip": self.previous_clip,
            "Next clip": lambda: self.go(self.cuts.next_clip(self.player.position())),
            "Back one frame": lambda: self.step(-self.frame_ms()),
            "Forward one frame": lambda: self.step(self.frame_ms()),
            "Back one second": lambda: self.step(-1000),
            "Forward one second": lambda: self.step(1000),
            "Full screen": lambda: self.set_full_screen(not self.full_screen),
            "Settings": self.open_settings,
        }
        self.full_screen = False
        self.shortcuts = {}
        for name, action in actions.items():
            self.shortcuts[name] = QShortcut(self)
            self.shortcuts[name].activated.connect(lambda action=action: self.timeline.busy() or action())

        for name in ("Play / Pause", "Trim start", "Trim end", "Split", "Remove / Restore",
                     "Show / Hide removed", "Export", "Full screen", "Settings"):
            self.shortcuts[name].setAutoRepeat(False)

        escape = self.escape = QShortcut(QKeySequence(Qt.Key_Escape), self)
        escape.activated.connect(lambda: self.set_full_screen(False))
        escape.setEnabled(False)
        self.bar = FullScreenBar(actions, self)
        self.bar.seek.connect(lambda time: self.go(self.cuts.pos(time)))
        self.toolbar = Toolbar(actions)
        self.export_button = ExportButton(actions)
        self.buttons = {**self.toolbar.buttons, **self.export_button.buttons}
        self.time = self.toolbar.time
        self.result = self.toolbar.result
        self.volume = Volume(self.options["volume"], self.options["muted"])
        self.volume.changed.connect(self.apply_volume)
        self.apply_volume()
        self.about = QWidget()
        self.update_button = QToolButton()
        self.update_button.setFocusPolicy(Qt.NoFocus)
        self.update_button.clicked.connect(self.start_update)
        self.update_button.hide()
        about = QHBoxLayout(self.about)
        about.setContentsMargins(0, 0, 0, 0)
        about.addWidget(QLabel(f"SimpleEdit {VERSION}"))
        about.addWidget(self.update_button)
        self.updater = Updater(self)
        self.updater.available.connect(self.update_available)
        self.updater.notes.connect(self.show_notes)
        self.keys = load_keys()
        self.apply_keys()
        self.apply_theme()
        QGuiApplication.styleHints().colorSchemeChanged.connect(self.apply_theme)

        layout = QVBoxLayout(self)
        layout.addWidget(self.video, 1)
        layout.addWidget(self.toolbar)
        layout.addWidget(self.timeline)
        # Equal sides keep the version in the middle.
        bottom = self.bottom = QGridLayout()
        bottom.addWidget(self.volume, 0, 0, Qt.AlignLeft)
        bottom.addWidget(self.about, 0, 1)
        bottom.addWidget(self.export_button, 0, 2, Qt.AlignRight)
        bottom.setColumnStretch(0, 1)
        bottom.setColumnStretch(2, 1)
        layout.addLayout(bottom)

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
        self.player.playingChanged.connect(self.playing_changed)
        self.player.errorOccurred.connect(
            lambda _, message: QMessageBox.critical(self, "SimpleEdit", f"Can't play this video:\n{message}"))
        self.open_video()

    def open_video(self):
        if not self.cuts:
            self.setWindowTitle(f"{self.path.name} - SimpleEdit")
            self.timeline.open(self.path)
            self.video.clear()
            self.set_enabled(False)
        self.player.setSource(QUrl.fromLocalFile(str(self.path.resolve())))
        self.player.pause()  # shows the first frame

    def close_video(self):
        """Let go of the file."""
        self.timeline.stop()
        for player in (self.player, *self.others):
            player.setSource(QUrl())
        for player in self.others:
            player.deleteLater()
        self.others = []

    def open_other(self, path):
        """Another video was opened while this window was already there."""
        self.set_full_screen(False)
        self.setWindowState(self.windowState() & ~Qt.WindowMinimized)
        self.raise_()
        self.activateWindow()
        self.next_path = Path(path)
        self.open_next()

    def open_next(self):
        path = self.next_path
        if not path:
            return
        if QApplication.activeModalWidget() or QApplication.activePopupWidget() or self.timeline.busy():
            QTimer.singleShot(300, self.open_next)  # first let the user finish that
            return
        self.next_path = None
        if path != self.path.resolve():
            self.leave_video(f"opening {path.name}", lambda: self.open_file(path))

    def leave_video(self, before, go_on):
        """Go on with something that closes the video, after asking about unsaved changes."""
        if self.cuts and self.cuts.clips != self.saved:
            self.export(before, go_on)
        else:
            go_on()

    def check_updates(self):
        # Without the installer there is nothing to update: then this runs from source.
        if self.options["check_updates"] and getattr(sys, "frozen", False):
            self.updater.check()

    def check_updated(self):
        """The first start of a new version shows its release notes, or a later one if they can't be loaded."""
        if self.options["version"] == VERSION or not getattr(sys, "frozen", False):
            return
        if read():
            self.updater.load_notes()
        else:  # the very first start, so nothing was updated
            self.remember(version=VERSION)

    def show_notes(self, notes):
        if self.occupied():
            QTimer.singleShot(300, lambda: self.show_notes(notes))
            return
        self.remember(version=VERSION)
        if notes:
            NotesDialog(VERSION, notes, self).exec()

    def remember(self, **options):
        self.options.update(options)
        try:
            save(**options)
        except OSError:
            pass  # then it comes up again next time

    def occupied(self):
        """Whether a message would get in the way now."""
        return bool(self.full_screen or self.timeline.busy()
                    or QApplication.activeModalWidget() or QApplication.activePopupWidget())

    def update_available(self, version):
        if self.occupied():
            QTimer.singleShot(300, lambda: self.update_available(version))
            return
        self.update_button.setText(f"Update to {version}")
        self.update_button.show()
        if self.options["postponed"] == version:
            return  # already asked, the button is enough
        box = QMessageBox(QMessageBox.Information, "SimpleEdit",
                          f"SimpleEdit {version} is available. You have {VERSION}.", parent=self)
        update = box.addButton("Update", QMessageBox.AcceptRole)
        box.addButton("Later", QMessageBox.RejectRole)
        box.setDefaultButton(update)
        box.exec()
        if box.clickedButton() == update:
            self.start_update()
            return
        self.remember(postponed=version)

    def start_update(self):
        self.player.pause()
        self.leave_video("updating SimpleEdit", self.download_update)

    def download_update(self):
        progress = QProgressDialog("Downloading the update...", "Cancel", 0, 100, self)
        progress.setWindowTitle("Updating - SimpleEdit")
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        progress.setAutoClose(False)
        progress.setAutoReset(False)
        progress.setValue(0)
        updater = self.updater

        def show_progress(done, total):
            if total > 0:
                progress.setValue(done * 100 // total)
                progress.setLabelText(f"Downloading the update... {done / 1e6:.0f} of {total / 1e6:.0f} MB")

        def end():
            updater.progress.disconnect(show_progress)
            updater.downloaded.disconnect(downloaded)
            updater.failed.disconnect(failed)
            progress.hide()  # close() would count as canceling
            progress.deleteLater()

        def downloaded():
            end()
            try:
                updater.start_setup()
            except OSError as problem:
                QMessageBox.critical(self, "SimpleEdit", f"Couldn't start the installer:\n{problem}")
                return
            self.close()  # the installer can't replace a program that is running

        def failed(problem):
            end()
            QMessageBox.critical(self, "SimpleEdit", f"Couldn't download the update:\n{problem}")

        def canceled():
            end()
            updater.cancel()

        updater.progress.connect(show_progress)
        updater.downloaded.connect(downloaded)
        updater.failed.connect(failed)
        progress.canceled.connect(canceled)
        updater.download()

    def open_file(self, path):
        self.close_video()
        self.path = path
        self.cuts = None
        self.last = 0
        self.open_video()

    def showEvent(self, event):
        super().showEvent(event)
        tint_title_bar(self)

    def set_full_screen(self, on):
        """Only the video and its playback controls, without the removed parts."""
        if on == self.full_screen:
            return
        self.full_screen = on
        for name, shortcut in self.shortcuts.items():
            shortcut.setEnabled(not on or name in PLAYBACK)
        self.escape.setEnabled(on)
        for part in (self.toolbar, self.timeline, self.about, self.export_button):
            part.setVisible(not on)
        if on:
            self.before = self.windowState(), self.saveGeometry(), self.cuts.hide
            self.margins = self.layout().contentsMargins()
            self.layout().setContentsMargins(0, 0, 0, 0)
            self.cuts.hide = True  # this makes times count only what is kept
            self.bar.start(self.volume)
            self.showFullScreen()
        else:
            state, _, self.cuts.hide = self.before
            self.bar.stop()
            self.bottom.addWidget(self.volume, 0, 0, Qt.AlignLeft)
            self.layout().setContentsMargins(self.margins)
            self.setWindowState(state)
        self.changed()

    def closeEvent(self, event):
        geometry = self.before[1] if self.full_screen else self.saveGeometry()
        try:
            save(volume=self.volume.slider.value(), muted=self.volume.muted,
                 window=bytes(geometry.toBase64()).decode())
        except OSError:
            pass  # not worth keeping the window open for
        self.timeline.stop()
        super().closeEvent(event)

    def set_enabled(self, enabled):
        """Everything but Settings needs a loaded video."""
        for name, control in [*self.shortcuts.items(), *self.buttons.items()]:
            control.setEnabled(enabled or name == "Settings")

    def apply_keys(self):
        for name, key in self.keys.items():
            self.shortcuts[name].setKey(QKeySequence(key))
        for buttons in (self.toolbar, self.export_button, self.bar):
            buttons.show_keys(self.keys)

    def open_settings(self):
        dialog = SettingsDialog(self.keys, self.options, self)
        checked = self.options["check_updates"]
        if dialog.exec():
            self.keys = dialog.keys()
            self.apply_keys()
            self.options.update(dialog.options())
            set_theme(self.options["theme"])
            if self.options["check_updates"] and not checked:
                self.check_updates()
            if self.video.ambient != self.options["ambient"]:
                self.video.set_ambient(self.options["ambient"])

    def apply_volume(self):
        for player in (self.player, *self.others):
            player.audioOutput().setVolume(self.volume.slider.value() / 100)
            player.audioOutput().setMuted(self.volume.muted)

    def apply_theme(self):
        """Also runs when Windows switches between light and dark."""
        for buttons in (self.toolbar, self.export_button, self.bar):
            buttons.apply_theme()
        self.volume.apply_theme()
        self.about.setStyleSheet(styled(UPDATE_STYLE))
        tint_title_bar(self)
        self.timeline.update()

    def loaded(self, duration):
        if duration <= 0:
            return
        tracks = len(self.player.audioTracks())
        if not self.others:
            self.others = [self.track_player(i) for i in range(tracks) if i != self.player.activeAudioTrack()]
            self.apply_volume()
        if not self.cuts:
            self.cuts = Cuts(duration)
            self.saved = self.cuts.clips[:]  # what is not lost when another video is opened
            self.timeline.set_cuts(self.cuts)
            self.timeline.show_audio(tracks)
            self.set_enabled(True)
            self.moved(0)

    def track_player(self, track):
        """Plays one more audio track along with the video."""
        player = QMediaPlayer(self)
        player.setAudioOutput(QAudioOutput(player))

        def pick_track(status):
            if status == QMediaPlayer.LoadedMedia:
                player.setActiveVideoTrack(-1)
                player.setActiveAudioTrack(track)

        player.mediaStatusChanged.connect(pick_track)
        player.setSource(self.player.source())
        return player

    def play_others(self, pos):
        self.settling.start()
        for player in self.others:
            player.setPosition(pos)
            player.play()

    def sync_others(self, pos):
        """Jumping takes some players longer than others, so bring those that are off back in line."""
        if self.settling.isActive():
            return
        for player in self.others:
            if player.isPlaying() and abs(player.position() - pos) > OUT_OF_SYNC:
                player.setPosition(pos)
                self.settling.start()

    def playing_changed(self, playing):
        self.bar.playing = playing
        for buttons in (self.toolbar, self.bar):
            buttons.set_icon("Play / Pause", "pause" if playing else "play")
        if playing:
            self.play_others(self.player.position())
        else:
            for player in self.others:
                player.pause()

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
            self.sync_others(pos)
        self.last = pos
        if not self.timeline.edge:  # then the playhead stays, for the side to snap to
            self.timeline.pos = pos
        self.timeline.update()
        self.toolbar.set_icon("Show / Hide removed", "show-removed" if self.cuts.hide else "hide-removed")
        kept = self.cuts.kept_indexes(self.timeline.targets())
        self.toolbar.set_icon("Remove / Restore", "delete" if kept else "restore")
        self.buttons["Undo"].setEnabled(bool(self.cuts.undos))
        self.buttons["Redo"].setEnabled(bool(self.cuts.redos))
        length = sum(end - start for start, end in self.cuts.kept())
        self.bar.show_time(self.cuts.time(pos), self.cuts.total())
        self.time.setText(f"{timecode(self.cuts.time(pos))} / {timecode(self.cuts.total())}")
        self.result.setText(f"Result {timecode(length)}")
        self.result.setVisible(length != self.cuts.total())  # otherwise the total already says it

    def go(self, pos):
        self.last = pos
        self.player.setPosition(pos)
        if self.player.isPlaying():
            self.play_others(pos)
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

    def replace_original(self, part, target):
        """Swap in the finished export and open it. The original has to be closed for that."""
        self.close_video()
        try:
            if not QFile.moveToTrash(str(self.path)):
                part.unlink(missing_ok=True)
                raise OSError(f"{self.path.name} could not be moved to the Recycle Bin, so it was not changed. "
                              "Another program may be using it.")
            os.replace(part, target)
            self.path = target
            self.cuts = None
        finally:
            self.open_video()

    def export(self, before="", go_on=None):
        """With go_on, this asks about the unsaved changes before something, and then calls it.
        When saving fails or gets canceled, the question comes back."""
        self.player.pause()
        ranges = self.cuts.kept()
        clips = self.cuts.clips[:]
        ffmpeg = find_ffmpeg()
        if not go_on and not ranges:
            QMessageBox.warning(self, "SimpleEdit", "Everything is removed, so there is nothing to export.")
            return
        if not go_on and not ffmpeg:
            QMessageBox.critical(self, "SimpleEdit", "ffmpeg was not found.")
            return
        dialog = ExportDialog(self.path, self, before, can_save=bool(ranges and ffmpeg))
        if not dialog.exec():
            return
        if dialog.discard:
            go_on()
            return

        def not_saved():
            if go_on:
                self.export(before, go_on)

        overwrite, output = dialog.overwrite, dialog.target()
        if not overwrite:
            name, _ = QFileDialog.getSaveFileName(self, "Export", str(output), "MP4 video (*.mp4)")
            if not name:
                return not_saved()
            output = Path(name)
            overwrite = output.exists() and output.samefile(self.path)  # the file window already asked
        dates = {}
        if self.options["keep_dates"]:
            original = QFileInfo(str(self.path))
            dates = {kind: original.fileTime(kind)
                     for kind in (QFileDevice.FileBirthTime, QFileDevice.FileModificationTime)}

        # Encode next to the target and swap at the end, so a failed export never destroys a file.
        part = output.with_name(f"{output.stem}.part{output.suffix}")
        total = sum(end - start for start, end in ranges)
        size = self.video.sink.videoSize()
        size = (QSize(16, 9) if size.isEmpty() else size).scaled(480, 270, Qt.KeepAspectRatio)
        progress = ExportProgress(size, total, self)
        frames = Thumbnails(self.path, round(size.height() * self.devicePixelRatioF()), progress)

        def load_frame(time):
            _, rest = cut(ranges, min(time, total - 1))
            frames.load([rest[0][0]])

        frames.loaded.connect(lambda: progress.bar.show_picture(frames.pictures.pop(frames.current)))
        load_frame(0)
        progress.show()
        process = QProcess(self)

        def read_progress():
            for line in bytes(process.readAllStandardOutput()).decode().splitlines():
                key, _, value = line.partition("=")
                if key == "out_time_us" and value.isdigit():
                    time = min(int(value) // 1000, total)
                    progress.bar.setValue(time)
                    load_frame(time)

        def finished(code, status):
            frames.stop()  # it has the original open, which may get replaced now
            progress.hide()
            progress.deleteLater()
            error = bytes(process.readAllStandardError()).decode(errors="replace")[-1500:]
            process.deleteLater()
            try:
                if not progress.canceled and code == 0 and status == QProcess.NormalExit:
                    if overwrite:
                        self.replace_original(part, output)
                    else:
                        os.replace(part, output)
                        self.saved = clips
                    if dates:
                        copy_dates(dates, output)
                    if go_on:
                        go_on()
                    else:
                        QMessageBox.information(self, "SimpleEdit", f"Saved {output}")
                    return
                part.unlink(missing_ok=True)
            except OSError as problem:
                error = str(problem)
            if not progress.canceled:
                QMessageBox.critical(self, "SimpleEdit", f"Export failed:\n{error}")
            not_saved()

        process.readyReadStandardOutput.connect(read_progress)
        process.finished.connect(finished)
        progress.rejected.connect(process.kill)
        process.start(ffmpeg, ffmpeg_args(self.path, ranges, len(self.player.audioTracks()), part, bool(dates)))

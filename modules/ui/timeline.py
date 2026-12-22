import math

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QMenu, QWidget

from modules.ui.theme import color
from modules.ui.thumbnails import Thumbnails
from modules.ui.waveform import Waveform

MARGIN = 14  # room for the playhead handle and the first label
RULER = 28
TRACK = 72
WAVE = 44  # height of the audio under the frames
SNAP = 8  # pixels from the playhead where a dragged side jumps to it
GRAB = 6  # pixels around the side of a clip where it can be dragged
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
    edge_dragged = Signal(int)  # the position to show meanwhile
    edge_moved = Signal(int, bool, int)
    moved = Signal(int, int)
    merge = Signal(list)

    def __init__(self, path):
        super().__init__()
        self.show_audio(False)
        self.setAccessibleName("Timeline")
        self.cuts = None
        self.pos = 0
        self.edge = None  # the side being dragged: clip index, is it the right side
        self.pressed = None  # index of the clip the mouse went down on
        self.moving = None  # the clip being dragged to another place
        self.shown = {}  # where the clips are drawn while they slide
        self.animation = QTimer(self, interval=16)
        self.animation.timeout.connect(self.animate)
        self.setMouseTracking(True)  # for the cursor over the sides
        self.selected = set()  # start positions of the clips picked with Ctrl+click
        self.thumbnails = Thumbnails(path, round(TRACK * self.devicePixelRatioF()), self)
        self.thumbnails.loaded.connect(self.thumbnail_loaded)
        self.waveform = Waveform(path, self)
        self.waveform.loaded.connect(self.update)
        # Waits until resizing the window is over.
        self.resized = QTimer(self, singleShot=True, interval=300)
        self.resized.timeout.connect(self.load_thumbnails)

    def set_cuts(self, cuts):
        self.cuts = cuts
        self.thumbnails.load([0])  # the first one tells how wide they are
        self.waveform.load()

    def show_audio(self, audio):
        """Makes room for the waveform, if the video has sound."""
        self.clip_height = TRACK + (WAVE if audio else 0)
        self.setFixedHeight(RULER + self.clip_height + 4)

    def stop(self):
        """Close the video file."""
        self.thumbnails.stop()
        self.waveform.stop()

    def clear(self):
        """Forget the video, because the file changed."""
        self.cuts = None
        self.selected.clear()
        self.thumbnails.pictures.clear()
        self.thumbnails.tried.clear()
        self.update()

    def thumbnail_loaded(self):
        if len(self.thumbnails.pictures) == 1:
            self.load_thumbnails()
        self.update()

    def load_thumbnails(self):
        if self.thumbnails.pictures:
            self.thumbnails.load([pos for clip in self.cuts.visible() for part in clip.ranges
                                  for _, pos in self.slots(*part)])

    def slots(self, start, end):
        """The pictures that cover this part of the video: pixels from the start of the video to
        the left edge of the picture, and the position in the middle of it."""
        width, scale = self.picture_width(), self.scale()
        return [(i * width, min(int((i + 0.5) * width / scale), self.cuts.duration - 1))
                for i in range(int(start * scale / width), math.ceil(end * scale / width))]

    def picture_width(self):
        picture = next(iter(self.thumbnails.pictures.values()))
        return max(TRACK * picture.width() / picture.height(), 20)

    def resizeEvent(self, _):
        self.resized.start()

    def duration(self):
        return self.cuts.total()

    def targets(self):
        """Positions of the selected clips, or else of the one under the playhead."""
        return sorted(self.selected) or [self.pos]

    def scale(self):
        """Pixels per millisecond. It stays the same while a side is dragged, to keep it under the mouse."""
        return self.edge_scale if self.edge else (self.width() - 2 * MARGIN) / self.duration()

    def left(self):
        """Where the timeline starts. With clips hidden, a dragged left side pulls along what is before it."""
        if self.edge and not self.edge[1]:
            return MARGIN + (self.edge_total - self.duration()) * self.scale()
        return MARGIN

    def time_at(self, x):
        return max(0, min(int((x - MARGIN) / self.scale()), self.duration() - 1))

    def pos_at(self, x):
        """The position in the video that is shown at x."""
        return self.cuts.pos(self.time_at(x))

    def start_of(self, pos):
        return self.cuts.at(pos).ranges[0][0]

    def paintEvent(self, _):
        if not self.cuts:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.moving:  # the squares have nothing to do with time
            self.paint_ruler(painter)
        self.paint_clips(painter)
        if not self.moving:
            self.paint_playhead(painter)

    def paint_ruler(self, painter):
        font = painter.font()
        font.setPointSize(8)
        painter.setFont(font)
        step, parts = ruler_step(self.scale() * 1000)
        for i in range(self.duration() * parts // (step * 1000) + 1):
            x = self.left() + i * step * 1000 / parts * self.scale()
            if i % parts == 0:
                painter.setPen(color("ruler"))
                text = label(i // parts * step)
                # A label at the very end shifts left to stay inside.
                x = min(x, self.width() - painter.fontMetrics().horizontalAdvance(text) / 2 - 1)
                painter.drawText(QRectF(x - 40, 0, 80, 16), Qt.AlignCenter, text)
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(color("dim"))
                painter.drawEllipse(QPointF(x, 8), 1.5, 1.5)

    def layout(self):
        """Every clip with its left edge and width. While a clip is dragged around they are small squares."""
        if not self.moving:
            return {clip: (self.left() + start * self.scale(), (end - start) * self.scale())
                    for start, end, clip in self.cuts.spans()}
        clips = [clip for clip in self.cuts.visible() if clip != self.moving]
        clips.insert(self.move_to, self.moving)
        places = {clip: (self.row + i * self.pitch, self.pitch) for i, clip in enumerate(clips)}
        places[self.moving] = (self.move_x - self.pitch / 2, self.pitch)
        return places

    def slide(self):
        """Call before a change, to let the clips slide to their new places."""
        self.shown = self.layout()
        self.animation.start()

    def animate(self):
        """One step towards the layout, so that clips slide into place."""
        settled = not self.moving
        shown = {}
        for clip, (left, width) in self.layout().items():
            old_left, old_width = self.shown.get(clip, (left, width))
            if abs(left - old_left) + abs(width - old_width) > 1:
                settled = False
                left = old_left + (left - old_left) * 0.3
                width = old_width + (width - old_width) * 0.3
            shown[clip] = left, width
        self.shown = {} if settled else shown
        if settled:
            self.animation.stop()
        self.update()

    def paint_clips(self, painter):
        if self.moving:
            highlighted = [self.moving]
        else:
            highlighted = [self.cuts.at(pos) for pos in ([self.edge_pos] if self.edge else self.targets())]
        places = self.shown or self.layout()
        # The dragged clip comes last, on top of the others.
        for clip in sorted(places, key=lambda clip: clip == self.moving):
            left, width = places[clip]
            rect = QRectF(left + 1, RULER, max(width - 2, 1), self.clip_height)
            if self.moving:
                space = (self.clip_height - TRACK) / 2  # squares show no audio
                rect.adjust(2, space, -2, -space)
            if clip == self.moving:
                rect.translate(0, -10)
            self.paint_clip(painter, clip, rect, clip in highlighted)

    def paint_clip(self, painter, clip, rect, highlighted):
        painter.fillRect(rect, color("clip" if clip.keep else "removed"))
        if self.thumbnails.pictures:
            painter.save()
            painter.setClipRect(rect)
            if self.moving:
                painter.fillRect(rect, QColor("#101014"))
                self.paint_square(painter, clip, rect)
            else:
                self.paint_frames(painter, clip, rect)
            painter.restore()
        if self.clip_height > TRACK and not self.moving:
            painter.save()
            self.paint_wave(painter, clip, rect)
            painter.restore()
        if not clip.keep:
            painter.fillRect(rect, color("removed cover"))
        painter.setBrush(Qt.NoBrush)
        if not clip.keep and rect.width() > 60:
            painter.setPen(color("removed text"))
            painter.drawText(rect, Qt.AlignCenter, "removed")
        painter.setPen(QPen(color("accent" if highlighted else "clip" if clip.keep else "removed edge"), 2))
        painter.drawRect(rect.adjusted(1, 1, -1, -1))
        if clip.keep and highlighted and rect.width() > 24 and not self.moving:
            for x in (rect.left(), rect.right() - 6):  # handles
                painter.fillRect(QRectF(x, rect.top(), 6, rect.height()), color("accent"))
                painter.fillRect(QRectF(x + 2, rect.center().y() - 8, 2, 16), QColor("#1e1e1e"))

    def paint_square(self, painter, clip, rect):
        """The frame from the middle of the clip."""
        start, end = max(clip.ranges, key=lambda part: part[1] - part[0])
        picture, width = self.thumbnails.nearest((start + end) / 2), self.picture_width()
        painter.drawPixmap(QRectF(rect.center().x() - width / 2, rect.top(), width, TRACK), picture,
                           QRectF(picture.rect()))

    def paint_frames(self, painter, clip, rect):
        """The frames along the clip. They keep their place in the video, so moving a clip loads nothing new."""
        scale, width, left = self.scale(), self.picture_width(), rect.left() - 1
        for start, end in clip.ranges:
            part = QRectF(left, rect.top(), (end - start) * scale, TRACK)
            painter.setClipRect(rect & part)
            for x, pos in self.slots(start, end):
                picture = self.thumbnails.nearest(pos)
                painter.drawPixmap(QRectF(left + x - start * scale, rect.top(), width, TRACK), picture,
                                   QRectF(picture.rect()))
            left = part.right()

    def paint_wave(self, painter, clip, rect):
        """How loud the clip is, one line per pixel."""
        row = QRectF(rect.left(), rect.top() + TRACK, rect.width(), WAVE)
        painter.fillRect(row, color("wave back"))
        painter.setClipRect(row & QRectF(self.rect()))
        painter.setRenderHint(QPainter.Antialiasing, False)
        painter.setPen(color("wave"))
        scale, middle, lines = self.scale(), row.center().y(), []
        left = rect.left() - 1
        for start, end in clip.ranges:
            right = left + (end - start) * scale
            for x in range(math.ceil(max(left, 0)), math.ceil(min(right, self.width()))):
                pos = start + (x - left) / scale
                height = self.waveform.loudest(pos, min(pos + 1 / scale, end)) / 255 * (WAVE / 2 - 4)
                lines.append(QLineF(x, middle - height, x, middle + height))
            left = right
        painter.drawLines(lines)

    def paint_playhead(self, painter):
        x = self.left() + self.cuts.time(self.pos) * self.scale()
        painter.setPen(Qt.NoPen)
        # An edge keeps the line visible on bright pictures.
        painter.fillRect(QRectF(x - 2, RULER, 4, self.height() - RULER), color("playhead edge"))
        painter.setBrush(color("playhead"))
        painter.drawPolygon([QPointF(x - 6, RULER - 12), QPointF(x + 6, RULER - 12), QPointF(x + 6, RULER - 5),
                             QPointF(x, RULER), QPointF(x - 6, RULER - 5)])
        painter.drawRect(QRectF(x - 1, RULER - 3, 2, self.height() - RULER + 3))

    def edge_at(self, x):
        """The side of a kept clip close to x, as (clip index, is it the right side)."""
        clips, scale, found = self.cuts.visible(), self.scale(), []
        for i, (start, end, clip) in enumerate(self.cuts.spans()):
            for right, time, beside in ((False, start, i - 1), (True, end, i + 1)):
                inside = (x - MARGIN - time * scale) * (-1 if right else 1)
                # Between two kept clips, each one is grabbed from its own half.
                outside = 0 if 0 <= beside < len(clips) and clips[beside].keep else GRAB
                if clip.keep and -outside <= inside <= min(GRAB, (end - start) * scale / 3):
                    found.append((abs(inside), self.cuts.clips.index(clip), right))
        return min(found)[1:] if found else None

    def distance_to_playhead(self, index, right):
        """How far this side has to move to end up at the playhead, or None if it can't."""
        cuts, clip = self.cuts, self.cuts.clips[index]
        if cuts.at(self.pos) == clip:
            distance = cuts.offset(self.pos) - (clip.length() if right else 0)
        else:
            distance = self.pos - (clip.ranges[-1][1] if right else clip.ranges[0][0])
            before = cuts.clips
            cuts.clips = before[:]  # only to try it
            reached = cuts.move_edge(index, right, distance) == self.pos
            cuts.clips = before
            if not reached:
                return None
        return distance if abs(distance) * self.scale() >= 1 else 0

    def drag_edge(self, x):
        by = round((x - self.press_x) / self.scale())
        if self.edge_snap is not None and abs(by - self.edge_snap) * self.scale() <= SNAP:
            by = self.edge_snap
        self.edge_by = by
        self.cuts.clips = self.edge_before[:]
        side = self.cuts.move_edge(*self.edge, by)
        self.edge_pos = side - 1 if self.edge[1] else side
        self.edge_dragged.emit(self.edge_pos)

    def drop_edge(self, x):
        by = self.edge_by
        if by is not None and self.cuts.hide:
            self.slide()
        edge, self.edge = self.edge, None
        self.cuts.clips = self.edge_before
        if by is not None:
            self.edge_moved.emit(*edge, by)
        else:
            self.seek.emit(self.pos_at(x))
            self.selection_changed.emit()

    def start_moving(self):
        self.shown = self.layout()
        self.moving = self.cuts.visible()[self.pressed]
        count, room = len(self.cuts.visible()), self.width() - 2 * MARGIN
        self.pitch = min(TRACK + 6, room / count)
        # The squares gather around the mouse, as far as they fit.
        self.row = max(MARGIN, min(self.press_x - (self.pressed + 0.5) * self.pitch,
                                   MARGIN + room - count * self.pitch))
        self.move_to = self.pressed
        self.setCursor(Qt.ClosedHandCursor)
        self.animation.start()

    def drag_clip(self, x):
        self.move_x = x
        if not self.moving:
            self.start_moving()
        if self.move_to != self.pressed or abs(x - self.press_x) > self.pitch / 2:
            self.move_to = max(0, min(int((x - self.row) // self.pitch), len(self.cuts.visible()) - 1))

    def drop_clip(self):
        self.moving = None
        self.setCursor(Qt.ArrowCursor)
        self.moved.emit(self.pressed, self.move_to)

    def mousePressEvent(self, event):
        if not self.cuts or self.busy() or event.button() != Qt.LeftButton:
            return
        x = self.press_x = event.position().x()
        control = event.modifiers() & Qt.ControlModifier
        on_ruler = event.position().y() < RULER
        self.pressed = None
        if not control and not on_ruler and (edge := self.edge_at(x)):
            # edge_by stays None for a plain click.
            self.edge_scale, self.edge_total, self.edge_by = self.scale(), self.duration(), None
            self.edge, self.edge_before = edge, self.cuts.clips
            self.edge_snap = self.distance_to_playhead(*edge)
            ranges = self.cuts.clips[edge[0]].ranges
            self.edge_pos = ranges[-1][1] - 1 if edge[1] else ranges[0][0]
            self.selected.clear()
            return
        if control:
            # The clip under the playhead already looks selected, so it is part of the selection.
            self.selected = self.selected or {self.start_of(self.pos)}
            clicked = self.start_of(self.pos_at(x))
            if clicked in self.selected and len(self.selected) > 1:
                self.selected.remove(clicked)
            else:
                self.selected.add(clicked)
        else:
            self.selected.clear()
            self.seek.emit(self.pos_at(x))
            if not on_ruler and len(self.cuts.visible()) > 1:
                self.pressed = self.cuts.visible().index(self.cuts.at(self.pos_at(x)))
        self.selection_changed.emit()

    def mouseMoveEvent(self, event):
        if not self.cuts:
            return
        x = event.position().x()
        held = event.buttons() & Qt.LeftButton
        if not held and self.busy():
            self.drop(x)  # the release got lost
        elif self.edge:
            # A few pixels of movement still count as a click.
            if self.edge_by is not None or abs(x - self.press_x) >= 3:
                self.drag_edge(x)
        elif not event.buttons():
            on_edge = event.position().y() >= RULER and self.edge_at(x)
            self.setCursor(Qt.SizeHorCursor if on_edge else Qt.ArrowCursor)
        elif held and self.pressed is not None:
            if self.moving or abs(x - self.press_x) >= 8:
                self.drag_clip(x)
        elif held and not event.modifiers() & Qt.ControlModifier:
            self.seek.emit(self.pos_at(x))

    def mouseReleaseEvent(self, event):
        if self.busy() and event.button() == Qt.LeftButton:
            self.drop(event.position().x())

    def busy(self):
        """Is something being dragged that changes the clips?"""
        return bool(self.edge or self.moving)

    def drop(self, x):
        if self.edge:
            self.drop_edge(x)
        else:
            self.drop_clip()

    def contextMenuEvent(self, event):
        if not self.cuts or self.busy():
            return
        clicked = self.pos_at(event.pos().x())
        # On a selected clip the menu is for the whole selection.
        targets = self.targets() if self.start_of(clicked) in self.selected else [clicked]
        kept = self.cuts.kept_indexes(targets)
        menu = QMenu(self)
        menu.addAction("Split", lambda: self.split.emit(self.pos))
        menu.addAction("Split here", lambda: self.split.emit(clicked))
        menu.addAction("Merge", lambda: self.merge.emit(targets)).setEnabled(len(kept) > 1)
        menu.addSeparator()
        menu.addAction("Delete" if kept else "Restore", lambda: self.toggle.emit(targets))
        menu.exec(event.globalPos())
        menu.deleteLater()

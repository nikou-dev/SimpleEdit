from time import monotonic

from PySide6.QtCore import QSignalBlocker, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QSlider, QVBoxLayout

from modules.ui.timeline import label
from modules.ui.toolbar import STYLE, Buttons
from modules.ui.volume import SLIDER

HIDE_AFTER = 2.5  # seconds without moving the mouse


class FullScreenBar(Buttons):
    """The controls over the full screen preview. They are a window of their own, because nothing
    inside the main window can be drawn over the video."""
    seek = Signal(int)
    style_sheet = STYLE + SLIDER + """
QFrame#panel { background: {card}; border: 1px solid {card edge}; border-radius: 12px; }
"""

    def __init__(self, actions, parent):
        super().__init__(actions, parent, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_AlwaysShowToolTips)  # this window is never the active one
        self.playing = False
        self.mouse = None
        self.moved_at = 0
        self.cursor_hidden = False
        self.progress = QSlider(Qt.Horizontal)
        self.progress.setFocusPolicy(Qt.NoFocus)
        self.progress.setAccessibleName("Progress")
        self.progress.valueChanged.connect(self.seek)
        self.time = QLabel()
        self.time.setObjectName("time")

        transport = QHBoxLayout()
        transport.addWidget(self.button("Previous clip", "step-back"))
        play = self.button("Play / Pause", "play")
        play.setObjectName("play")
        play.setIconSize(QSize(22, 22))
        transport.addWidget(play)
        transport.addWidget(self.button("Next clip", "step-forward"))
        self.right = QHBoxLayout()
        self.right.setSpacing(10)
        self.right.addStretch()
        self.right.addWidget(self.button("Full screen", "exit-full-screen"))

        # Equal sides keep the play button in the middle.
        controls = QGridLayout()
        controls.addWidget(self.time, 0, 0)
        controls.addLayout(transport, 0, 1)
        controls.addLayout(self.right, 0, 2)
        controls.setColumnStretch(0, 1)
        controls.setColumnStretch(2, 1)
        panel = QFrame()
        panel.setObjectName("panel")
        rows = QVBoxLayout(panel)
        rows.setContentsMargins(18, 12, 18, 10)
        rows.addWidget(self.progress)
        rows.addLayout(controls)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(panel)
        self.apply_theme()
        self.timer = QTimer(self, interval=100)
        self.timer.timeout.connect(self.refresh)

    def start(self, volume):
        self.right.insertWidget(1, volume)
        self.mouse = None
        self.timer.start()

    def stop(self):
        self.timer.stop()
        self.hide()
        self.hide_cursor(False)

    def show_time(self, time, total):
        if not self.progress.isSliderDown():
            with QSignalBlocker(self.progress):
                self.progress.setRange(0, total - 1)
                self.progress.setValue(time)
        self.time.setText(f"{label(time // 1000)} / {label(total // 1000)}")

    def refresh(self):
        """Shows the controls while they are needed. Asking for the mouse position also works over the video."""
        window = self.parentWidget()
        if not window.isActiveWindow():
            self.hide_cursor(False)
            return
        width = min(860, window.width() - 40)
        height = self.sizeHint().height()
        area = window.geometry()
        self.setGeometry(area.center().x() - width // 2, area.bottom() - height - 28, width, height)
        mouse = QCursor.pos()
        if mouse != self.mouse:
            self.mouse = mouse
            self.moved_at = monotonic()
        needed = (not self.playing or self.progress.isSliderDown() or monotonic() - self.moved_at < HIDE_AFTER
                  or self.isVisible() and self.geometry().contains(mouse))
        if needed != self.isVisible():
            self.setVisible(needed)
        self.hide_cursor(not needed)

    def hide_cursor(self, hidden):
        if hidden != self.cursor_hidden:
            self.cursor_hidden = hidden
            if hidden:
                QGuiApplication.setOverrideCursor(Qt.BlankCursor)
            else:
                QGuiApplication.restoreOverrideCursor()

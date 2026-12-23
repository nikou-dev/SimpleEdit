from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QSlider, QToolButton, QWidget

from modules.ui.theme import icon, styled

SLIDER = """
QSlider { height: 20px; }
QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: {pressed}; }
QSlider::sub-page:horizontal { height: 4px; border-radius: 2px; background: {icon}; }
QSlider::sub-page:horizontal:disabled { background: {dim}; }
QSlider::handle:horizontal { width: 12px; margin: -4px 0; border-radius: 6px; background: {icon}; }
"""
STYLE = SLIDER + """
QToolButton { border: none; border-radius: 6px; padding: 5px; }
QToolButton:hover { background: {hover}; }
QToolButton:pressed { background: {pressed}; }
QLabel { color: {faint text}; }
"""


class Volume(QWidget):
    """How loud the preview plays. Exports are not affected."""
    changed = Signal()

    def __init__(self, volume, muted):
        super().__init__()
        self.muted = muted
        self.button = QToolButton()
        self.button.setIconSize(QSize(18, 18))
        self.button.setFocusPolicy(Qt.NoFocus)
        self.button.clicked.connect(lambda: self.set_muted(not self.muted))
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(volume)
        self.slider.setFixedWidth(100)
        self.slider.setFocusPolicy(Qt.NoFocus)  # so that the arrow keys keep moving through the video
        self.slider.setAccessibleName("Volume")
        self.slider.valueChanged.connect(lambda: self.set_muted(False))
        self.label = QLabel()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for part in (self.button, self.slider, self.label):
            layout.addWidget(part)
        self.apply_theme()

    def apply_theme(self):
        self.setStyleSheet(styled(STYLE))
        self.refresh()

    def set_muted(self, muted):
        self.muted = muted
        self.refresh()
        self.changed.emit()

    def refresh(self):
        name = "Unmute" if self.muted else "Mute"
        self.button.setIcon(icon("muted" if self.muted or not self.slider.value() else "volume"))
        self.button.setToolTip(name)
        self.button.setAccessibleName(name)
        self.label.setText(f"{self.slider.value()}%")

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QToolButton, QWidget

from modules.ui.theme import icon as load_icon, styled

STYLE = """
QToolButton { border: none; border-radius: 6px; padding: 7px; }
QToolButton:hover { background: {hover}; }
QToolButton:pressed { background: {pressed}; }
QLabel#time { color: {icon}; }
QLabel#result { color: {faint text}; }
QToolButton#play { background: {play}; border-radius: 20px; padding: 9px; }
QToolButton#play:hover { background: {play hover}; }
QToolButton#play:disabled { background: {dim}; }
QToolButton#export { background: {button}; color: {icon}; padding: 7px 12px; }
QToolButton#export:hover { background: {hover}; }
QToolButton#export:pressed { background: {pressed}; }
QToolButton#export:disabled { color: {dim}; }
"""


UPDATE_STYLE = """
QLabel { color: {faint text}; }
QToolButton { background: {button}; color: {icon}; border: none; border-radius: 4px; padding: 2px 8px; }
QToolButton:hover { background: {hover}; }
"""


class Buttons(QWidget):
    """Icon buttons for actions, with the key in the tooltip."""
    style_sheet = STYLE

    def __init__(self, actions, *args):
        super().__init__(*args)
        self.actions_by_name = actions
        self.buttons = {}
        self.icons = {}

    def apply_theme(self):
        self.setStyleSheet(styled(self.style_sheet))
        for name, icon in self.icons.items():
            self.set_icon(name, icon)

    def button(self, name, icon):
        button = self.buttons[name] = QToolButton()
        button.setIconSize(QSize(20, 20))
        button.setAccessibleName(name)
        # A focused button would react to Space on top of the shortcut.
        button.setFocusPolicy(Qt.NoFocus)
        button.clicked.connect(self.actions_by_name[name])
        self.set_icon(name, icon)
        return button

    def set_icon(self, name, icon):
        self.icons[name] = icon
        self.buttons[name].setIcon(load_icon(icon))

    def show_keys(self, keys):
        for name, button in self.buttons.items():
            key = QKeySequence(keys[name]).toString(QKeySequence.NativeText)
            button.setToolTip(f"{name} ({key})" if key else name)


class ExportButton(Buttons):
    def __init__(self, actions):
        super().__init__(actions)
        export = self.button("Export", "export")
        export.setObjectName("export")
        export.setText("  Export")  # Qt has no setting for the gap after the icon
        export.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(export)
        self.apply_theme()


class Toolbar(Buttons):
    def __init__(self, actions):
        super().__init__(actions)
        self.time = QLabel()
        self.time.setObjectName("time")
        self.result = QLabel()
        self.result.setObjectName("result")
        self.result.setToolTip("Length of the exported video")

        tools = QHBoxLayout()
        for name, icon in (("Undo", "undo"), ("Redo", "redo"), ("Split", "split"), ("Trim start", "trim-start"),
                           ("Trim end", "trim-end"), ("Remove / Restore", "delete"),
                           ("Show / Hide removed", "hide-removed")):
            tools.addWidget(self.button(name, icon))
        tools.addStretch()

        transport = QHBoxLayout()
        transport.addWidget(self.button("Previous clip", "step-back"))
        play = self.button("Play / Pause", "play")
        play.setObjectName("play")
        play.setIconSize(QSize(22, 22))
        transport.addWidget(play)
        transport.addWidget(self.button("Next clip", "step-forward"))

        right = QHBoxLayout()
        right.addSpacing(8)
        right.addWidget(self.time)
        right.addSpacing(6)
        right.addWidget(self.result)
        right.addStretch()
        right.addWidget(self.button("Settings", "settings"))
        right.addWidget(self.button("Full screen", "full-screen"))

        # Equal sides keep the play button in the middle.
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for column, part in enumerate((tools, transport, right)):
            layout.addLayout(part, 0, column)
            layout.setColumnStretch(column, column != 1)
        self.apply_theme()

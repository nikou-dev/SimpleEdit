"""Keybinds and theme: the defaults, the saved file and the window to change them."""
import json
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFrame, QHBoxLayout, QKeySequenceEdit, QLabel,
                               QLineEdit, QMessageBox, QVBoxLayout)

from modules.ui.theme import THEMES, styled

SETTINGS = Path(os.environ["LOCALAPPDATA"]) / "SimpleEdit" / "settings.json"
DEFAULT_KEYS = {
    "Play / Pause": "Space",
    "Trim start": "I",
    "Trim end": "O",
    "Split": "S",
    "Remove / Restore": "Delete",
    "Show / Hide removed": "H",
    "Export": "Ctrl+S",
    "Undo": "Ctrl+Z",
    "Redo": "Ctrl+Y",
    "Previous clip": "Ctrl+Left",
    "Next clip": "Ctrl+Right",
    "Back one frame": "Left",
    "Forward one frame": "Right",
    "Back one second": "Shift+Left",
    "Forward one second": "Shift+Right",
    "Settings": "Ctrl+,",
}
COLUMNS = (
    {
        "Appearance": ["Theme"],
        "Playback": ["Play / Pause", "Previous clip", "Next clip", "Back one frame", "Forward one frame",
                     "Back one second", "Forward one second"],
    },
    {
        "Editing": ["Split", "Trim start", "Trim end", "Remove / Restore", "Show / Hide removed", "Undo", "Redo"],
        "General": ["Export", "Settings"],
    },
)
STYLE = """
QLabel#heading { font-size: 15px; font-weight: 600; }
QLabel#hint { color: {faint text}; }
QFrame#card { background: {card}; border: 1px solid {card edge}; border-radius: 8px; }
QFrame#line { background: {card edge}; border: none; }
QKeySequenceEdit QLineEdit { background: {field}; border: 1px solid {card edge}; border-radius: 5px; padding: 4px 8px; }
QKeySequenceEdit QLineEdit:hover { border-color: {dim}; }
QKeySequenceEdit QLineEdit:focus { border-color: {accent}; }
"""


def load_keys():
    """Saved keys over the defaults; a missing or broken file means defaults."""
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))["keybinds"]
        # An action added since the file was saved gets no key if its default is already taken.
        return {name: saved[name] if isinstance(saved.get(name), str) else "" if key in saved.values() else key
                for name, key in DEFAULT_KEYS.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return dict(DEFAULT_KEYS)


def load_theme():
    try:
        theme = json.loads(SETTINGS.read_text(encoding="utf-8"))["theme"]
        return theme if theme in THEMES else "System"
    except (OSError, ValueError, KeyError, TypeError):
        return "System"


def save_settings(keys, theme):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps({"theme": theme, "keybinds": keys}, indent=2), encoding="utf-8")


class KeyEdit(QKeySequenceEdit):
    def __init__(self, key):
        super().__init__(QKeySequence(key))
        self.setMaximumSequenceLength(1)
        self.setFixedWidth(140)
        self.findChild(QLineEdit).setPlaceholderText("None")

    # A clear button in every box all the time would be a lot to look at.
    def enterEvent(self, event):
        self.setClearButtonEnabled(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.setClearButtonEnabled(False)
        super().leaveEvent(event)


class SettingsDialog(QDialog):
    def __init__(self, keys, theme, parent):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setFocusPolicy(Qt.ClickFocus)
        self.setStyleSheet(styled(STYLE))
        self.theme = QComboBox()
        self.theme.addItems(THEMES)
        self.theme.setCurrentText(theme)
        self.theme.setFixedWidth(140)
        self.edits = {name: KeyEdit(key) for name, key in keys.items()}

        columns = QHBoxLayout()
        columns.setSpacing(28)
        for sections in COLUMNS:
            column = QVBoxLayout()
            column.setSpacing(8)
            for title, names in sections.items():
                heading = QLabel(title)
                heading.setObjectName("heading")
                column.addWidget(heading)
                column.addWidget(self.card(names))
                column.addSpacing(14)
            column.addStretch()
            columns.addLayout(column, 1)

        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel
                               | QDialogButtonBox.RestoreDefaults)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        box.button(QDialogButtonBox.RestoreDefaults).clicked.connect(self.restore_defaults)
        for button in box.buttons():
            button.setFocusPolicy(Qt.NoFocus)

        hint = QLabel("To change a key, click its box and press the new one.")
        hint.setObjectName("hint")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 22)
        layout.addWidget(hint)
        layout.addSpacing(14)
        layout.addLayout(columns)
        layout.addWidget(box)
        self.setMinimumWidth(780)
        self.setFocus()  # so a stray key press doesn't rebind the first action

    def card(self, names):
        """The settings of one section, with a line between them."""
        card = QFrame()
        card.setObjectName("card")
        rows = QVBoxLayout(card)
        rows.setContentsMargins(16, 6, 12, 6)
        rows.setSpacing(6)
        for name in names:
            if rows.count():
                line = QFrame()
                line.setObjectName("line")
                line.setFixedHeight(1)
                rows.addWidget(line)
            row = QHBoxLayout()
            row.addWidget(QLabel(name))
            row.addStretch()
            row.addWidget(self.theme if name == "Theme" else self.edits[name])
            rows.addLayout(row)
        return card

    def keys(self):
        return {name: edit.keySequence().toString() for name, edit in self.edits.items()}

    def restore_defaults(self):
        self.theme.setCurrentText("System")
        for name, key in DEFAULT_KEYS.items():
            self.edits[name].setKeySequence(QKeySequence(key))

    def accept(self):
        used = {}
        for name, key in self.keys().items():
            if key and key in used:
                QMessageBox.warning(self, "Settings", f"{key} is used by both {used[key]} and {name}.")
                return
            used[key] = name
        try:
            save_settings(self.keys(), self.theme.currentText())
        except OSError as problem:
            QMessageBox.critical(self, "Settings", f"Couldn't save the settings:\n{problem}")
            return
        super().accept()

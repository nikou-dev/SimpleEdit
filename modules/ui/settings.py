"""Keybinds: the defaults, the saved file and the window to change them."""
import json
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QKeySequenceEdit,
                               QMessageBox, QVBoxLayout)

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


def load_keys():
    """Saved keys over the defaults; a missing or broken file means defaults."""
    try:
        saved = json.loads(SETTINGS.read_text(encoding="utf-8"))["keybinds"]
        # An action added since the file was saved gets no key if its default is already taken.
        return {name: saved[name] if isinstance(saved.get(name), str) else "" if key in saved.values() else key
                for name, key in DEFAULT_KEYS.items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return dict(DEFAULT_KEYS)


def save_keys(keys):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps({"keybinds": keys}, indent=2), encoding="utf-8")


class SettingsDialog(QDialog):
    def __init__(self, keys, parent):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setFocusPolicy(Qt.ClickFocus)
        self.edits = {}
        form = QFormLayout()
        for name, key in keys.items():
            edit = QKeySequenceEdit(QKeySequence(key))
            edit.setMaximumSequenceLength(1)
            edit.setClearButtonEnabled(True)
            form.addRow(name, edit)
            self.edits[name] = edit

        box = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel
                               | QDialogButtonBox.RestoreDefaults)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        box.button(QDialogButtonBox.RestoreDefaults).clicked.connect(self.restore_defaults)
        for button in box.buttons():
            button.setFocusPolicy(Qt.NoFocus)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(box)
        self.setFocus()  # so a stray key press doesn't rebind the first action

    def keys(self):
        return {name: edit.keySequence().toString() for name, edit in self.edits.items()}

    def restore_defaults(self):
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
            save_keys(self.keys())
        except OSError as problem:
            QMessageBox.critical(self, "Settings", f"Couldn't save the settings:\n{problem}")
            return
        super().accept()

import re

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout

from modules.ui.theme import tint_title_bar

FORBIDDEN = r'[\\/:*?"<>|\x00-\x1f]'  # in Windows file names


class ExportDialog(QDialog):
    """Asks for the name, and whether to make a new clip or overwrite the original. When another video
    is about to be opened, it is also the question about unsaved changes."""

    def __init__(self, path, parent, opening=None, can_save=True):
        super().__init__(parent)
        self.setWindowTitle("Unsaved changes - SimpleEdit" if opening else "Export - SimpleEdit")
        self.path = path
        self.overwrite = False
        self.discard = False
        self.edit = QLineEdit(path.stem)
        self.edit.selectAll()
        text = f"Overwriting replaces {path.name} and moves the original to the Recycle Bin."
        self.replace = QPushButton("Overwrite original")
        if path.suffix.lower() == ".webm":
            text = "WebM videos can't be overwritten, only exported as a new MP4."
            self.replace.setEnabled(False)
        if not can_save:
            text = "There is nothing to export: everything is removed, or ffmpeg is missing."
            self.replace.setEnabled(False)
        info = QLabel(text)
        info.setWordWrap(True)
        self.new = QPushButton("Export as new clip")
        self.new.setDefault(True)
        self.new.setEnabled(can_save)
        cancel = QPushButton("Cancel")
        self.new.clicked.connect(lambda: self.choose(False))
        self.replace.clicked.connect(lambda: self.choose(True))
        cancel.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        if opening:
            leave = QPushButton("Continue without saving")
            leave.clicked.connect(self.leave)
            buttons.addWidget(leave)
            buttons.addSpacing(24)
        buttons.addStretch()
        for button in (self.new, self.replace, cancel):
            buttons.addWidget(button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(8)
        if opening:
            question = QLabel(f"You have unsaved changes to {path.name}. Save them before opening {opening.name}?")
            question.setWordWrap(True)
            question.setStyleSheet("font-size: 14px; font-weight: 600;")
            layout.addWidget(question)
            layout.addSpacing(8)
        layout.addWidget(QLabel("Name"))
        layout.addWidget(self.edit)
        layout.addSpacing(4)
        layout.addWidget(info)
        layout.addSpacing(10)
        layout.addLayout(buttons)
        self.setMinimumWidth(460)

    def showEvent(self, event):
        super().showEvent(event)
        tint_title_bar(self)

    def target(self):
        """The file to write. A new clip that keeps the name of the original gets "_edit" added."""
        suffix = self.path.suffix if self.overwrite else ".mp4"
        name = self.edit.text().strip()
        if name.lower().endswith(suffix.lower()):
            name = name[:-len(suffix)]
        name = name.rstrip(". ")
        if not self.overwrite and name.lower() == self.path.stem.lower():
            name += "_edit"
        return self.path.with_name(name + suffix) if name and not re.search(FORBIDDEN, name) else None

    def leave(self):
        self.discard = True
        self.accept()

    def choose(self, overwrite):
        self.overwrite = overwrite
        target = self.target()
        if not target:
            QMessageBox.warning(self, "SimpleEdit", 'Type a name without any of these: \\ / : * ? " < > |')
        elif overwrite and target.exists() and not target.samefile(self.path):
            QMessageBox.warning(self, "SimpleEdit", f"There is already another file named {target.name}.")
        else:
            self.accept()

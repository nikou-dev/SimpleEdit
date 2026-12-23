from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFrame, QLabel, QTextBrowser, QVBoxLayout

from modules.ui.theme import tint_title_bar


class NotesDialog(QDialog):
    """What changed in the version that is running now."""

    def __init__(self, version, notes, parent):
        super().__init__(parent)
        self.setWindowTitle("What's new")
        title = QLabel(f"SimpleEdit was updated to {version}")
        title.setStyleSheet("font-size: 18px; font-weight: 600;")
        text = QTextBrowser()
        text.setOpenExternalLinks(True)
        text.setFrameShape(QFrame.NoFrame)
        text.setStyleSheet("background: transparent;")
        text.document().setDocumentMargin(0)
        text.document().setMarkdown(notes, QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok)
        buttons.accepted.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(14)
        layout.addWidget(title)
        layout.addWidget(text)
        layout.addWidget(buttons)
        self.resize(540, 440)

    def showEvent(self, event):
        super().showEvent(event)
        tint_title_bar(self)

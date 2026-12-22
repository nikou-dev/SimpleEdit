"""SimpleEdit: split a video, cut parts out, export.

python simpleedit.py [video]        open the editor
python simpleedit.py --register     add "Edit in SimpleEdit" to the right-click menu of videos
python simpleedit.py --unregister   remove it
"""
import ctypes
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFileDialog

from modules.ui.editor import Editor
from modules.windows_menu.context_menu import EXTENSIONS, ICON, register, unregister


def main():
    argument = sys.argv[1] if len(sys.argv) > 1 else ""
    if argument == "--register":
        return register()
    if argument == "--unregister":
        return unregister()
    # Without its own ID, the taskbar shows Python's icon.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SimpleEdit")
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(ICON)))
    path = argument or QFileDialog.getOpenFileName(
        None, "Open video", "", f"Videos (*{' *'.join(EXTENSIONS)});;All files (*)")[0]
    if path:
        editor = Editor(path)
        editor.show()
        app.exec()


if __name__ == "__main__":
    main()

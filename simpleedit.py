"""SimpleEdit: split a video, cut parts out, export.

python simpleedit.py [video]        open the editor
python simpleedit.py --register     add "Edit in SimpleEdit" to the right-click menu of videos
python simpleedit.py --unregister   remove it
"""
import ctypes
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QProxyStyle, QStyle

from modules.core.instance import Instance
from modules.ui.editor import Editor
from modules.ui.settings import load_options
from modules.ui.theme import set_theme
from modules.windows_menu.context_menu import EXTENSIONS, ICON, register, unregister


class Style(QProxyStyle):
    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.SH_ToolTip_WakeUpDelay:
            return 0
        if hint == QStyle.SH_Slider_AbsoluteSetButtons:
            return Qt.LeftButton.value  # a click on a slider goes there, not just one step closer
        return super().styleHint(hint, option, widget, returnData)


def main():
    argument = sys.argv[1] if len(sys.argv) > 1 else ""
    if argument == "--register":
        return register()
    if argument == "--unregister":
        return unregister()
    # Without its own ID, the taskbar shows Python's icon.
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SimpleEdit")
    app = QApplication(sys.argv)
    app.setStyle(Style())
    set_theme(load_options()["theme"])
    app.setWindowIcon(QIcon(str(ICON)))
    path = argument or QFileDialog.getOpenFileName(
        None, "Open video", "", f"Videos (*{' *'.join(EXTENSIONS)});;All files (*)")[0]
    if not path:
        return
    path = str(Path(path).resolve())
    instance = Instance()
    if not instance.first and instance.send(path):
        return
    editor = Editor(path)
    instance.received.connect(editor.open_other)
    editor.show()
    editor.check_updated()
    editor.check_updates()
    app.exec()


if __name__ == "__main__":
    sys.exit(main())

"""The "Edit in SimpleEdit" entry in the Windows right-click menu."""
import ctypes
import os
import subprocess
import sys
import winreg
from pathlib import Path

EXTENSIONS = (".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".wmv")
# Per extension, because Windows ignores the shared "video" key for some file types.
MENU_KEYS = [rf"Software\Classes\SystemFileAssociations\{ext}\shell\SimpleEdit" for ext in EXTENSIONS]
FOLDER = Path(__file__).resolve().parent
MAIN_FILE = FOLDER.parent.parent / "simpleedit.py"
ICON = FOLDER.parent / "assets" / "icon.ico"
MANIFEST = FOLDER / "AppxManifest.xml"
# Removal waits for as long as the process hosting the menu DLL runs, so stop that first.
REMOVE_PACKAGE = (
    "Get-CimInstance Win32_Process -Filter \"Name='dllhost.exe'\""
    " | Where-Object CommandLine -like '*B80A7717-8DD6-464E-BE78-32BFA820A355*'"
    " | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue };"
    " Get-AppxPackage SimpleEdit.ContextMenu | Remove-AppxPackage")


def register():
    remove_keys()
    if getattr(sys, "frozen", False):  # the built program
        command = f'"{sys.executable}" "%1"'
    else:
        command = f'"{Path(sys.executable).with_name("pythonw.exe")}" "{MAIN_FILE}" "%1"'
    for menu_key in MENU_KEYS:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, menu_key) as key:
            winreg.SetValueEx(key, "", 0, winreg.REG_SZ, "Edit in SimpleEdit")
            winreg.SetValueEx(key, "Icon", 0, winreg.REG_SZ, str(ICON))
            winreg.SetValueEx(key, "MultiSelectModel", 0, winreg.REG_SZ, "Single")
        winreg.SetValue(winreg.HKEY_CURRENT_USER, menu_key + r"\command", winreg.REG_SZ, command)
    # The first Windows 11 menu only shows packaged entries. Remove first, in case the folder moved.
    manifest = str(MANIFEST).replace("'", "''")
    result = powershell(f"{REMOVE_PACKAGE}; Add-AppxPackage -Register '{manifest}'")
    if not result.returncode:
        # Windows also lists the packaged entry under "Show more options". Hide this one there,
        # but keep it, because the packaged entry launches the editor through it.
        for menu_key in MENU_KEYS:
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, menu_key) as key:
                winreg.SetValueEx(key, "ProgrammaticAccessOnly", 0, winreg.REG_SZ, "")
    refresh_explorer()
    print("Added 'Edit in SimpleEdit' to the video right-click menu.")
    if result.returncode:
        print("It is only under 'Show more options', because Windows refused the main menu entry."
              " That needs Windows 11 with Developer Mode on.\n" + result.stderr)
    return result.returncode


def unregister():
    remove_keys()
    result = powershell(REMOVE_PACKAGE)
    refresh_explorer()
    print("Removed." if not result.returncode else f"Couldn't remove the main menu entry:\n{result.stderr}")
    return result.returncode


def remove_keys():
    for menu_key in MENU_KEYS:
        for key in (menu_key + r"\command", menu_key):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)
            except FileNotFoundError:
                pass


def powershell(command):
    # PowerShell 7 passes on a module path that breaks the Appx commands in Windows PowerShell.
    env = {name: value for name, value in os.environ.items() if name.upper() != "PSMODULEPATH"}
    program = Path(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return subprocess.run([program, "-NoProfile", "-NonInteractive", "-Command",
                           f"$ErrorActionPreference = 'Stop'; {command}"],
                          env=env, capture_output=True, text=True, errors="replace",
                          creationflags=subprocess.CREATE_NO_WINDOW)


def refresh_explorer():
    ctypes.windll.shell32.SHChangeNotify(0x08000000, 0, None, None)  # SHCNE_ASSOCCHANGED

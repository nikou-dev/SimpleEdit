"""Builds dist/SimpleEdit-Setup.exe. The steps are in README.md."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from modules.core.version import VERSION  # noqa: E402

DIST = ROOT / "dist"
APP = DIST / "SimpleEdit"
ICON = ROOT / "modules" / "assets" / "icon.ico"
DATA = {
    "modules/assets": "modules/assets",
    "modules/windows_menu/AppxManifest.xml": "modules/windows_menu",
    "modules/windows_menu/SimpleEditMenu.dll": "modules/windows_menu",
    "modules/windows_menu/logo.png": "modules/windows_menu",
}


def main():
    ffmpeg = shutil.which("ffmpeg")
    makensis = shutil.which("makensis") or Path(os.environ["ProgramFiles(x86)"], "NSIS", "makensis.exe")
    if not ffmpeg or not Path(makensis).exists():
        sys.exit("ffmpeg (on PATH) and NSIS are needed to build the installer.")

    data = [arg for source, target in DATA.items() for arg in ("--add-data", f"{ROOT / source}{os.pathsep}{target}")]
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN",
                    "--windowed", "--name", "SimpleEdit", "--icon", ICON, *data, "--distpath", DIST,
                    "--workpath", DIST / "build", "--specpath", DIST / "build", ROOT / "simpleedit.py"],
                   check=True, cwd=ROOT)
    shutil.copy(ffmpeg, APP / "ffmpeg.exe")
    for text in HERE.glob("ffmpeg-*.txt"):
        shutil.copy(text, APP)

    setup = DIST / "SimpleEdit-Setup.exe"
    subprocess.run([makensis, "/V2", f"/DVERSION={VERSION}", f"/DAPP={APP}", f"/DICON={ICON}", f"/DOUTPUT={setup}",
                    HERE / "installer.nsi"], check=True)
    print(f"Built {setup}")


if __name__ == "__main__":
    main()

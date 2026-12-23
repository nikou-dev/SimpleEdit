"""Finds a newer release on GitHub, downloads its installer and starts it."""
import ctypes
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest

from modules.core.version import VERSION

LATEST = "https://api.github.com/repos/nikou-dev/SimpleEdit/releases/latest"
THIS = f"https://api.github.com/repos/nikou-dev/SimpleEdit/releases/tags/v{VERSION}"
DOWNLOADS = "https://github.com/nikou-dev/SimpleEdit/releases/download/"
SETUP = "SimpleEdit-Setup.exe"
FOLDER = "SimpleEdit-update-"  # start of the name of the temporary folder


def numbers(version):
    """(1, 4, 0) for "v1.4.0", or nothing for a tag that isn't a version."""
    match = re.fullmatch(r"v?(\d+(?:\.\d+)*)", version)
    return tuple(map(int, match[1].split("."))) if match else ()


def newer_release(data):
    """(version, address, SHA-256) of the installer in GitHub's answer, or None if there is nothing to update to."""
    try:
        release = json.loads(data)
        version = release["tag_name"].removeprefix("v")
        if numbers(version) <= numbers(VERSION):
            return None
        for asset in release["assets"]:
            address, digest = asset["browser_download_url"], asset["digest"] or ""
            if asset["name"] == SETUP and address.startswith(DOWNLOADS) and digest.startswith("sha256:"):
                return version, address, digest.removeprefix("sha256:")
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def release_notes(data):
    """The text of the release in GitHub's answer without how to install it, or None if there is no release."""
    try:
        return re.split(r"^#+ *Install", json.loads(data)["body"] or "", flags=re.MULTILINE)[0].strip()
    except (ValueError, KeyError, TypeError):
        return None


class Updater(QObject):
    available = Signal(str)  # the new version
    notes = Signal(str)  # of the version that is running
    progress = Signal("qlonglong", "qlonglong")  # bytes so far and in total
    downloaded = Signal()
    failed = Signal(str)  # only for downloads: a check that fails stays silent

    def __init__(self, parent):
        super().__init__(parent)
        self.network = QNetworkAccessManager(self)
        self.release = None
        self.folder = None
        self.reply = None

    def get(self, address, patience):
        request = QNetworkRequest(QUrl(address))
        request.setHeader(QNetworkRequest.UserAgentHeader, "SimpleEdit")  # GitHub refuses requests without one
        request.setTransferTimeout(patience)
        return self.network.get(request)

    def ask(self, address, answered):
        """Nothing happens when this fails."""
        reply = self.get(address, 10_000)

        def finished():
            reply.deleteLater()
            if reply.error() == QNetworkReply.NoError:
                answered(bytes(reply.readAll()))

        reply.finished.connect(finished)

    def check(self):
        for old in Path(tempfile.gettempdir()).glob(FOLDER + "*"):
            shutil.rmtree(old, ignore_errors=True)

        def answered(data):
            self.release = newer_release(data)
            if self.release:
                self.available.emit(self.release[0])

        self.ask(LATEST, answered)

    def load_notes(self):
        def answered(data):
            notes = release_notes(data)
            if notes is not None:
                self.notes.emit(notes)

        self.ask(THIS, answered)

    def download(self):
        _, address, digest = self.release
        # A new folder, so that the installer can't load anything that was already lying around.
        self.folder = Path(tempfile.mkdtemp(prefix=FOLDER))
        file = open(self.folder / SETUP, "wb")
        checksum = hashlib.sha256()
        problem = []
        reply = self.reply = self.get(address, 30_000)

        def read():
            data = bytes(reply.readAll())
            checksum.update(data)
            try:
                file.write(data)
            except OSError as error:  # the disk is full
                problem.append(str(error))
                reply.abort()

        def finished():
            reply.deleteLater()
            if reply.error() == QNetworkReply.NoError:
                read()
            try:
                file.close()
            except OSError as error:
                problem.append(str(error))
            if not problem and reply.error() == QNetworkReply.NoError:
                if checksum.hexdigest() == digest:
                    self.downloaded.emit()
                    return
                problem.append("The downloaded file is damaged.")
            shutil.rmtree(self.folder, ignore_errors=True)
            self.failed.emit(problem[0] if problem else reply.errorString())

        reply.readyRead.connect(read)
        reply.downloadProgress.connect(self.progress)
        reply.finished.connect(finished)

    def cancel(self):
        self.reply.abort()

    def start_setup(self):
        # The installer must not use files of this program, because it replaces them.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
        subprocess.Popen([self.folder / SETUP], cwd=self.folder,
                         env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})

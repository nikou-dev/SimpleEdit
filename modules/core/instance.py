"""Keeps SimpleEdit to one window: a second start hands its video to the first one."""
import ctypes
import getpass
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

NAME = f"SimpleEdit-{getpass.getuser()}"
PATIENCE = 4000  # ms to wait for the first one, which may still be starting


class Instance(QObject):
    received = Signal(str)

    def __init__(self):
        super().__init__()
        self.lock = QLockFile(str(Path(tempfile.gettempdir(), NAME + ".lock")))
        self.lock.setStaleLockTime(0)  # only a lock of a program that is gone may be taken over
        self.first = self.lock.tryLock(0)
        if self.first:
            self.server = QLocalServer(self)
            self.server.setSocketOptions(QLocalServer.UserAccessOption)
            self.server.newConnection.connect(self.connected)
            self.server.listen(NAME)

    def connected(self):
        socket = self.server.nextPendingConnection()
        socket.disconnected.connect(socket.deleteLater)

        def read():
            if socket.canReadLine():
                path = bytes(socket.readLine()).decode().rstrip("\n")
                socket.write(b"ok")
                socket.flush()
                self.received.emit(path)

        socket.readyRead.connect(read)
        read()

    def send(self, path):
        """Let the first one open the video. False when it doesn't answer."""
        # Windows only lets the program that was just started bring a window to the front.
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        socket = QLocalSocket()
        give_up = time.monotonic() + PATIENCE / 1000
        while time.monotonic() < give_up:
            socket.connectToServer(NAME)
            if socket.waitForConnected(500):
                socket.write(f"{path}\n".encode())
                return socket.waitForReadyRead(PATIENCE)
            time.sleep(0.1)
        return False

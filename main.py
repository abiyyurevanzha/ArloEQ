"""ArloEQ entry point: single-instance lock, Windows AppUserModelID, logging, and Qt loop."""

from __future__ import annotations

import ctypes
import logging
import sys
from logging.handlers import RotatingFileHandler

from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication

from core.constants import (
    APP_NAME,
    APP_USER_MODEL_ID,
    APP_VERSION,
    LOGS_DIR,
    SINGLE_INSTANCE_KEY,
)
from ui.main_window import MainWindow, load_brand_icon


def setup_logging() -> None:
    """Configure rotating file logging and concise console logging."""
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_file = LOGS_DIR / "arloeq.log"

    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(log_file, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8")
    file_handler.setFormatter(formatter)

    root = logging.getLogger()
    root.setLevel(logging.INFO)
    root.handlers.clear()
    root.addHandler(file_handler)
    if sys.stdout is not None:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setFormatter(formatter)
        root.addHandler(console_handler)


def set_windows_app_id() -> None:
    """Register AppUserModelID on Windows so taskbar icon and grouping work properly."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
        except Exception:
            pass


def notify_existing_instance() -> bool:
    """If ArloEQ is already running, ask it to show its window and return True."""
    socket = QLocalSocket()
    socket.connectToServer(SINGLE_INSTANCE_KEY)
    if socket.waitForConnected(250):
        socket.write(b"SHOW\n")
        socket.flush()
        socket.waitForBytesWritten(250)
        socket.disconnectFromServer()
        return True
    return False


def _install_exception_hook() -> None:
    """Ensure uncaught exceptions are recorded in logs/arloeq.log even under pythonw.exe."""
    logger = logging.getLogger("unhandled")

    def _handle_exception(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Unhandled exception", exc_info=(exc_type, exc_value, exc_tb))

    sys.excepthook = _handle_exception


def create_instance_server(on_show_request) -> QLocalServer:
    """Create the single-instance local IPC server and bind window restoration."""
    QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
    server = QLocalServer()

    def _handle_connection() -> None:
        conn = server.nextPendingConnection()
        if conn is not None:
            conn.waitForReadyRead(100)
            conn.close()
            conn.deleteLater()
            on_show_request()

    server.newConnection.connect(_handle_connection)
    server.listen(SINGLE_INSTANCE_KEY)
    return server


def main() -> int:
    """Launch the ArloEQ desktop application."""
    set_windows_app_id()
    setup_logging()
    _install_exception_hook()
    logger = logging.getLogger(__name__)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(load_brand_icon())

    if notify_existing_instance():
        logger.info("Existing ArloEQ instance activated; exiting duplicate launch.")
        return 0

    window = MainWindow(start_workers=True)
    server = create_instance_server(window.restore_from_tray)

    def _cleanup() -> None:
        try:
            server.close()
            QLocalServer.removeServer(SINGLE_INSTANCE_KEY)
        except Exception:
            pass
        window.shutdown()

    app.aboutToQuit.connect(_cleanup)
    window.show()

    logger.info("ArloEQ %s started.", APP_VERSION)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

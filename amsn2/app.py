import argparse
import logging
import os
import signal
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="amsn2", description="aMSN 2 for Escargot")
    parser.add_argument("-a", "--account", default=None)
    parser.add_argument("-p", "--password", default=None)
    parser.add_argument("-d", "--debug", action="store_true")
    parser.add_argument("--debug-protocol", action="store_true")
    options = parser.parse_args(argv)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger("amsn2").setLevel(logging.DEBUG if options.debug else logging.WARNING)
    logging.getLogger("papyon").setLevel(logging.DEBUG if options.debug_protocol else logging.ERROR)
    from amsn2 import paths
    log_path = os.path.join(paths.cache_dir(), "amsn2.log")
    try:
        fh = logging.FileHandler(log_path, mode="w", encoding="utf-8")
        fh.setLevel(logging.DEBUG)
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        for name in ("papyon", "amsn2"):
            lg = logging.getLogger(name)
            lg.addHandler(fh)
            lg.setLevel(logging.DEBUG)
        for h in logging.getLogger().handlers:
            h.setLevel(logging.DEBUG if (options.debug or options.debug_protocol) else logging.WARNING)
    except OSError:
        pass

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from papyon import compat
    from amsn2 import APP_ID, APP_NAME
    from amsn2.config import Config
    from amsn2.ui import style
    from amsn2.ui.mainwindow import MainWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setQuitOnLastWindowClosed(False)
    app.setStyle("Fusion")
    app.setPalette(style.palette())
    app.setStyleSheet(style.STYLESHEET)
    compat.use_qt()

    signal.signal(signal.SIGINT, lambda *a: app.quit())
    tick = QTimer()
    tick.start(500)
    tick.timeout.connect(lambda: None)

    win = MainWindow(Config(), options)
    win.show()
    return app.exec()

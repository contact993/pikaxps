"""XPSFit Studio entry point."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path


def main() -> int:
    smoke_test = "--ui-smoke-test" in sys.argv[1:]
    settings_tmp = tempfile.TemporaryDirectory() if smoke_test else None
    try:
        if settings_tmp is not None:
            from PySide6.QtCore import QSettings

            QSettings.setDefaultFormat(QSettings.Format.IniFormat)
            QSettings.setPath(
                QSettings.Format.IniFormat, QSettings.Scope.UserScope, settings_tmp.name
            )

        argv = [sys.argv[0], *(arg for arg in sys.argv[1:] if arg != "--ui-smoke-test")]
        return _run_app(argv, smoke_test)
    finally:
        if settings_tmp is not None:
            settings_tmp.cleanup()


def _run_app(argv: list[str], smoke_test: bool) -> int:
    from PySide6.QtWidgets import QApplication

    from .ui.main_window import MainWindow
    from .ui.theme import apply_theme

    app = QApplication(argv)
    app.setApplicationName("XPSFit Studio")
    app.setOrganizationName("xpsfit")
    apply_theme(app)
    win = MainWindow()
    if smoke_test:
        from .ui.windows_smoke import run

        try:
            return run(app, win)
        except Exception:
            log_path = os.environ.get("PIKAXPS_UI_SMOKE_LOG")
            if log_path:
                Path(log_path).write_text(traceback.format_exc(), encoding="utf-8")
                return 1
            raise
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())

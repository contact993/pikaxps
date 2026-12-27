"""Exercise the packaged application's main window controls on Windows CI."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PySide6.QtCore import QSettings
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QDialog, QFileDialog, QInputDialog, QMessageBox,
)

from .. import refdb
from ..core.spectrum import BackgroundSpec, Region
from .main_window import MainWindow


def _menu_actions(menu):
    for action in menu.actions():
        if action.isSeparator():
            continue
        submenu = action.menu()
        if submenu is not None:
            yield from _menu_actions(submenu)
        else:
            yield action


def _fixture_region() -> Region:
    x = np.linspace(280.0, 294.0, 281)
    y = np.full_like(x, 100.0)
    for center, area in ((284.8, 6000.0), (286.2, 1500.0),
                         (287.9, 600.0), (288.8, 600.0)):
        y += 0.9394 * area * np.exp(-4 * np.log(2) * ((x - center) / 1.3) ** 2) / 1.3
    region = Region(
        name="C 1s",
        x=x,
        y=y,
        background=BackgroundSpec(kind="SHIRLEY", lo=280.2, hi=293.8),
    )
    recipe = next(r for r in refdb.load_recipes() if r["id"] == "c1s_adventitious")
    region.peaks = refdb.recipe_peaks(recipe, area_unit=3000.0)
    return region


def _report(message: str) -> None:
    log_path = os.environ.get("PIKAXPS_UI_SMOKE_LOG")
    if log_path:
        Path(log_path).write_text(message + "\n", encoding="utf-8")
    elif sys.stdout is not None:
        print(message)


def run(app: QApplication, window: MainWindow) -> int:
    with tempfile.TemporaryDirectory() as settings_dir:
        QSettings.setDefaultFormat(QSettings.Format.IniFormat)
        QSettings.setPath(QSettings.Format.IniFormat, QSettings.Scope.UserScope, settings_dir)
        failures: list[str] = []
        prior_excepthook = sys.excepthook

        def capture_exception(exc_type, exc_value, exc_tb):
            failures.append("".join(traceback.format_exception(exc_type, exc_value, exc_tb)))

        def check_failures(control: str) -> None:
            if failures:
                details = "\n".join(failures)
                failures.clear()
                raise RuntimeError(f"{control} raised an exception:\n{details}")

        sys.excepthook = capture_exception
        try:
            with ExitStack() as stack:
                for method, result in (
                    (QFileDialog.getOpenFileName, ("", "")),
                    (QFileDialog.getOpenFileNames, ([], "")),
                    (QFileDialog.getSaveFileName, ("", "")),
                ):
                    stack.enter_context(patch.object(QFileDialog, method.__name__, return_value=result))
                stack.enter_context(patch.object(QFileDialog, "getExistingDirectory", return_value=""))
                stack.enter_context(patch.object(QInputDialog, "getText", return_value=("", False)))
                stack.enter_context(patch.object(QDialog, "exec", return_value=QDialog.DialogCode.Rejected))
                stack.enter_context(patch.object(QMessageBox, "exec", return_value=QDialog.DialogCode.Rejected))
                for method in ("warning", "critical", "information", "about"):
                    stack.enter_context(patch.object(QMessageBox, method, return_value=QMessageBox.StandardButton.Ok))
                stack.enter_context(patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No))
                stack.enter_context(patch.object(QDesktopServices, "openUrl", return_value=True))

                window.show()
                app.processEvents()
                if not window.isVisible():
                    raise RuntimeError("The main window did not become visible.")

                actions = list(_menu_actions(window.menuBar()))
                quit_actions = []
                action_count = 0
                for action in actions:
                    if action.text() in {"Quit", "종료", "退出"}:
                        quit_actions.append(action)
                        continue
                    action.trigger()
                    app.processEvents()
                    check_failures(f"Menu action {action.text()!r}")
                    if not window.isVisible():
                        raise RuntimeError(f"Menu action {action.text()!r} closed the main window.")
                    action_count += 1

                button_count = 0
                for button in list(window.findChildren(QAbstractButton)):
                    if not button.isEnabled():
                        continue
                    window.session.regions = [_fixture_region()]
                    window._refresh_region_list(select=0)
                    app.processEvents()
                    label = button.text() or button.toolTip() or type(button).__name__
                    button.click()
                    app.processEvents()
                    check_failures(f"Button {label!r}")
                    if not window.isVisible():
                        raise RuntimeError(f"Button {label!r} closed the main window.")
                    button_count += 1

                if action_count == 0 or button_count == 0:
                    raise RuntimeError("No menu actions or buttons were exercised.")

                if quit_actions:
                    quit_actions[0].trigger()
                else:
                    window.close()
                app.processEvents()
                if window.isVisible():
                    window.close()
                    app.processEvents()
                if window.isVisible():
                    raise RuntimeError("The main window did not close.")

                _report(f"UI smoke test passed: {action_count} menu actions, "
                        f"{button_count} buttons; main window closed.")
        finally:
            sys.excepthook = prior_excepthook
            if window.isVisible():
                window.close()
    return 0

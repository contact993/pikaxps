"""UI language helpers."""
from __future__ import annotations

import os
import sys

from ..i18n import LANGUAGES, current_language, set_language, t

__all__ = ["LANGUAGES", "current_language", "restart_app", "set_language", "t"]


def restart_app() -> None:
    """Relaunch the process so the new language applies cleanly."""
    if getattr(sys, "frozen", False):
        os.execv(sys.executable, [sys.executable])
    else:
        os.execv(sys.executable, [sys.executable, *sys.argv])

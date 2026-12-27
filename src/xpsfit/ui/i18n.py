"""Tiny inline i18n: t("English", "한국어", "简体中文") returns the active language's string.

Language is chosen once at startup (saved setting, then Korean OS locale,
otherwise Simplified Chinese) and changed from the Help ▸ Language menu
(applied on restart). Keeping translations inline avoids a separate catalogue.
"""
from __future__ import annotations

from PySide6.QtCore import QLocale, QSettings

_LANG: str | None = None
LANGUAGES = {"en": "English", "ko": "한국어", "zh": "中文（简体）"}


def _settings() -> QSettings:
    return QSettings("xpsfit", "PikaXPS")


def current_language() -> str:
    global _LANG
    if _LANG is None:
        saved = _settings().value("language", "")
        if saved in LANGUAGES:
            _LANG = saved
        else:
            locale_name = QLocale.system().name()
            if locale_name.startswith("zh"):
                _LANG = "zh"
            elif locale_name.startswith("ko"):
                _LANG = "ko"
            else:
                _LANG = "zh"
    return _LANG


def set_language(lang: str) -> None:
    """Persist the language choice (takes effect on next launch)."""
    global _LANG
    if lang in LANGUAGES:
        _LANG = lang
        _settings().setValue("language", lang)


def t(en: str, ko: str, zh: str | None = None) -> str:
    lang = current_language()
    if lang == "ko":
        return ko
    if lang == "zh":
        return zh if zh is not None else en
    return en


def restart_app() -> None:
    """Relaunch the process so the new language applies cleanly."""
    import os
    import sys

    if getattr(sys, "frozen", False):
        os.execv(sys.executable, [sys.executable])
    else:
        os.execv(sys.executable, [sys.executable, *sys.argv])

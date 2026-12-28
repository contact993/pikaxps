from pathlib import Path

from xpsfit.ui import help_panel
from xpsfit.refdb import load_recipes


def test_simplified_chinese_help_resolves_localized_topics(monkeypatch):
    monkeypatch.setattr(help_panel, "current_language", lambda: "zh")

    path = help_panel._resolve("workflow.md")

    assert path.parent.name == "zh"
    assert path.is_file()


def test_recipes_include_simplified_chinese_labels_and_descriptions():
    recipes = load_recipes()

    assert recipes
    assert all(recipe.get("name_zh") for recipe in recipes)
    assert all(recipe.get("description_zh") for recipe in recipes)

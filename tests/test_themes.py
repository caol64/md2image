import pytest

from md2image.themes.loader import (
    ThemeValidationError,
    available_themes,
    load_theme,
    theme_from_mapping,
)


def test_builtin_themes_are_listed():
    names = available_themes()

    assert "notebook" in names
    assert "minimalist" in names


def test_load_notebook_theme():
    theme = load_theme("notebook")

    assert theme.name == "notebook"
    assert theme.canvas.width == 1400
    assert theme.canvas.height is None
    assert theme.background.effect == "paper"
    assert theme.grid.effect == "handdrawn"


def test_load_minimalist_theme():
    theme = load_theme("minimalist")

    assert theme.name == "minimalist"
    assert theme.grid.effect == "straight"
    assert theme.highlight.effect == "none"


def test_unknown_theme_lists_available_options():
    with pytest.raises(ThemeValidationError, match="可用主题"):
        load_theme("no-such-theme")


def test_unknown_effect_is_rejected_instead_of_silently_degrading():
    with pytest.raises(ThemeValidationError, match="table.grid.effect"):
        load_theme("notebook", overrides={"table": {"grid": {"effect": "crayon"}}})


def test_unknown_top_level_key_is_rejected():
    with pytest.raises(ThemeValidationError, match="未知配置项"):
        load_theme("notebook", overrides={"typos": {}})


def test_invalid_color_is_rejected():
    with pytest.raises(ThemeValidationError, match="typography.color"):
        load_theme("notebook", overrides={"typography": {"color": "not-a-color"}})


def test_cli_overrides_beat_theme_values():
    theme = load_theme("notebook", overrides={"canvas": {"width": 1200}})

    assert theme.canvas.width == 1200
    assert theme.canvas.padding_left == 80


def test_new_theme_can_be_added_without_touching_code(tmp_path):
    theme_dir = tmp_path / "brand"
    theme_dir.mkdir()
    (theme_dir / "theme.yaml").write_text(
        "name: brand\n"
        "canvas:\n  background: '#FFFFFF'\n  width: 900\n"
        "table:\n  grid:\n    effect: straight\n"
        "background:\n  noise: 0\n",
        encoding="utf-8",
    )

    theme = load_theme(theme_dir)

    assert theme.name == "brand"
    assert theme.canvas.width == 900
    assert theme.grid.effect == "straight"
    # 没写的配置项回落到系统默认值
    assert theme.fonts.body_size == 50


def test_theme_from_mapping_applies_overrides_on_top_of_builtin():
    theme = theme_from_mapping({"render": {"seed": 7}}, base="minimalist")

    assert theme.name == "minimalist"
    assert theme.render.seed == 7


def test_latin_font_is_configurable():
    theme = load_theme("notebook", overrides={"typography": {"latin": {"font": "x.ttf", "size": 39}}})

    assert theme.fonts.latin == "x.ttf"
    assert theme.fonts.latin_size == 39


def test_latin_uses_bold_and_code_keeps_regular():
    for name in ("notebook", "minimalist"):
        theme = load_theme(name)
        assert theme.fonts.latin == "JetBrainsMono-Bold.ttf", f"{name} 的西文应为 Bold"
        assert theme.fonts.code == "JetBrainsMono-Regular.ttf", f"{name} 的行内代码应保持 Regular"


def test_latin_font_can_be_disabled_to_use_one_font_everywhere():
    theme = load_theme("notebook", overrides={"typography": {"latin": {"font": None}}})

    assert theme.fonts.latin is None


def test_invalid_latin_size_is_rejected():
    with pytest.raises(ThemeValidationError, match="typography.latin.size"):
        load_theme("notebook", overrides={"typography": {"latin": {"size": 0}}})

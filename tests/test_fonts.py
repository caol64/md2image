import warnings

import pytest

from md2image.rendering.fonts import (
    BODY_FONT_FILENAME,
    CODE_FONT_FILENAME,
    FontMissingError,
    FontSpec,
    glyph_available,
    load_font,
    reset_missing_glyph_warnings,
    resolve_font_path,
    warn_missing_glyphs,
)

UNSUPPORTED = "\u3105"  # 扩展区汉字，手写体没有覆盖


def test_fonts_are_resolved_from_bundled_dir():
    assert resolve_font_path(BODY_FONT_FILENAME).exists()
    assert resolve_font_path(CODE_FONT_FILENAME).exists()


def test_body_font_covers_chinese_ascii_and_punctuation(body_font):
    for char in ("检", "Q", "4", "，", "。"):
        assert glyph_available(body_font, char)


def test_body_font_reports_missing_glyph(body_font):
    assert not glyph_available(body_font, UNSUPPORTED)


def test_code_font_is_monospace(code_font):
    assert code_font.getlength("MMMM") == pytest.approx(code_font.getlength("iiii"))


def test_missing_font_raises_with_actionable_message(tmp_path):
    with pytest.raises(FontMissingError, match="重新安装|复制字体"):
        load_font(FontSpec(tmp_path / "nope.ttf", 24))


def test_missing_glyph_warning_is_deduplicated(body_font):
    reset_missing_glyph_warnings()
    with pytest.warns(UserWarning, match="缺少"):
        warn_missing_glyphs(f"你好{UNSUPPORTED}", body_font)

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        warn_missing_glyphs(f"你好{UNSUPPORTED}", body_font)
    assert not [item for item in recorded if "缺少" in str(item.message)]


@pytest.fixture()
def body_font():
    return load_font(FontSpec(resolve_font_path(BODY_FONT_FILENAME), 48))


@pytest.fixture()
def code_font():
    return load_font(FontSpec(resolve_font_path(CODE_FONT_FILENAME), 44))

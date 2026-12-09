import pytest
from PIL import Image, ImageStat

from md2image import render
from md2image.rendering.engine import RenderError, render_to_file
from md2image.table.layout import LayoutError

TABLE = """| Check | Default | Change it to |
|:---|:---:|:---:|
| Ollama context | 4,096 (24GB Mac too) | 65,536 |
| LM Studio context | 8,192 | 65,536 |
"""


def test_render_returns_rgba_image():
    image = render(TABLE)

    assert image.mode == "RGBA"
    assert image.width > 0 and image.height > 0


def _differs(left, right) -> bool:
    """Pillow 13 的 ImageChops.difference 对 RGBA 图不返回有效 bbox，改用灰度统计比较。"""
    left_rgb = left.convert("RGB")
    right_rgb = right.convert("RGB")
    if left_rgb.size != right_rgb.size:
        return True
    from PIL import ImageChops

    return ImageStat.Stat(ImageChops.difference(left_rgb, right_rgb)).extrema[0][1] > 0


def test_canvas_width_matches_theme():
    assert render(TABLE).width == 1400


def test_fixed_height_overrides_auto_height():
    auto = render(TABLE)
    fixed = render(TABLE, height=auto.height + 100)

    assert fixed.height == auto.height + 100


def test_scale_multiplies_canvas_size():
    normal = render(TABLE)
    doubled = render(TABLE, scale=2)

    assert doubled.width == normal.width * 2
    # 高度由取整后的文字高度累加得出，允许 1px/行级的取整误差
    assert abs(doubled.height - normal.height * 2) <= 4 * (len(TABLE.strip().splitlines()) + 1)


def test_narrow_canvas_raises():
    with pytest.raises((LayoutError, RenderError)):
        render(TABLE, width=60)


def test_background_uses_paper_color():
    image = render(TABLE).convert("RGB")
    corner = image.getpixel((5, 5))

    assert corner == pytest.approx((245, 240, 228), abs=6)


def test_text_is_drawn():
    image = render(TABLE).convert("L")

    histogram = image.histogram()
    assert sum(histogram[:80]) > 0, "画面上应该有深色像素"


def test_highlight_darkens_the_highlighted_row():
    plain = render(TABLE).convert("RGB")
    marked = render(TABLE, highlight_rows=[0]).convert("RGB")

    assert sum(ImageStat.Stat(marked).sum) < sum(ImageStat.Stat(plain).sum)


def test_highlight_rows_out_of_range_raise():
    with pytest.raises(RenderError, match="highlight-rows"):
        render(TABLE, highlight_rows=[99])


@pytest.mark.parametrize("image_format", ["png", "webp"])
def test_render_to_file(tmp_path, image_format):
    path = render_to_file(TABLE, output=tmp_path / f"out.{image_format}", image_format=image_format)

    assert path.exists()
    with Image.open(path) as image:
        assert image.size == render(TABLE).size


def test_unknown_output_format_raises(tmp_path):
    with pytest.raises(RenderError, match="不支持的输出格式"):
        render_to_file(TABLE, output=tmp_path / "out.bmp", image_format="bmp")


def test_two_renders_are_pixel_identical():
    first = render(TABLE, highlight_rows=[0])
    second = render(TABLE, highlight_rows=[0])

    assert not _differs(first, second)


def test_different_seeds_change_handdrawn_detail_but_not_layout():
    a = render(TABLE, seed=1)
    b = render(TABLE, seed=2)

    assert a.size == b.size
    assert _differs(a, b)


def test_chinese_and_latin_use_different_fonts_in_one_cell():
    """混排单元格里中英文各走一套字体：中文字形明显更粗，笔画墨量分布不同。"""
    from md2image.rendering.fonts import BODY_FONT_FILENAME, CODE_FONT_FILENAME, resolve_font_path
    from md2image.table.measure import build_measurer

    measurer = build_measurer(
        regular=resolve_font_path(BODY_FONT_FILENAME),
        size=48,
        code=resolve_font_path(CODE_FONT_FILENAME),
        code_size=40,
        latin=resolve_font_path(CODE_FONT_FILENAME),
        latin_size=40,
    )

    assert measurer.face_for_char("中").path.name == BODY_FONT_FILENAME
    assert measurer.face_for_char("A").path.name == CODE_FONT_FILENAME


def test_mixed_language_table_renders():
    image = render("| 检查项 | 默认值 |\n|---|---|\n| Ollama 上下文 | 4,096（24GB） |\n", highlight_rows=[0])

    assert image.width == 1400
    assert image.height > 0


def test_latin_and_code_fonts_are_independent():
    """--code-font 只换代码字体，不能连带改掉正文西文。"""
    from md2image.rendering.engine import render as engine_render

    plain = render(TABLE).convert("RGB")
    bold_latin = engine_render(TABLE, latin_font="JetBrainsMono-Bold.ttf").convert("RGB")
    regular_latin = engine_render(TABLE, latin_font="JetBrainsMono-Regular.ttf").convert("RGB")

    assert _differs(bold_latin, regular_latin), "换西文字体应该改变输出"
    assert not _differs(plain, bold_latin), "主题默认西文就是 Bold"


# --- 透明背景 -------------------------------------------------------------


def _alpha_at(image, x: int, y: int) -> int:
    """getpixel 的返回类型随图像模式变化，这里统一取 alpha 通道。"""
    return int(image.convert("RGBA").getpixel((x, y))[3])


def test_transparent_output_has_alpha_background():
    image = render(TABLE, transparent=True)

    assert image.mode == "RGBA"
    assert _alpha_at(image, 0, 0) == 0, "左上角应该完全透明"
    assert _alpha_at(image, image.width - 1, 0) == 0


def test_transparent_output_still_draws_content():
    image = render(TABLE, highlight_rows=[0], transparent=True).convert("RGBA")

    assert len(image.getchannel("A").point(lambda value: 255 if value == 255 else 0).getcolors() or []) >= 1
    assert image.getchannel("A").getextrema()[1] == 255, "文字与线条必须是不透明的"


def test_transparent_output_is_tighter_than_paper_output():
    paper = render(TABLE)
    transparent = render(TABLE, transparent=True)

    assert transparent.width == paper.width, "宽度仍按画布宽度对齐列宽"
    assert transparent.height < paper.height, "透明图不该保留纸张那圈大留白"


def test_transparent_png_round_trips_through_file(tmp_path):
    path = render_to_file(TABLE, output=tmp_path / "t.png", transparent=True)
    with Image.open(path) as image:
        assert image.mode == "RGBA"
        assert _alpha_at(image, 0, 0) == 0


def test_transparent_respects_explicit_size():
    image = render(TABLE, transparent=True, width=900)

    assert image.width == 900


def test_light_theme_is_available_and_readable_on_dark_background():
    from md2image import available_themes

    assert "notebook-light" in available_themes()
    light = render(TABLE, theme="notebook-light", transparent=True).convert("L")
    brightest = light.getextrema()[1]
    # 浅色主题的文字应该偏亮，贴到深色卡片上才看得见
    assert isinstance(brightest, int) and brightest > 220

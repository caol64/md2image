"""渲染入口：解析 → 布局 → 绘制 → 导出。"""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image, features

from md2image.rendering.fonts import FontMissingError, resolve_font_path
from md2image.table.layout import LayoutError, LayoutSettings, calculate_layout
from md2image.table.measure import build_measurer
from md2image.table.model import Table
from md2image.table.parser import parse_table
from md2image.table.render import RenderPlan, render_plan
from md2image.themes.loader import THEMES_DIR, Theme, ThemeValidationError, load_theme

SUPPORTED_FORMATS = ("png", "webp")

# 透明输出时四周保留的呼吸空间（设计单位）
TRANSPARENT_MARGIN = 12


class RenderError(ValueError):
    """渲染参数或输出格式不合法。"""


def _base_dir(theme: Theme) -> Path:
    return theme.source.parent if theme.source is not None else THEMES_DIR


def _normalize_highlight_rows(rows: list[int] | tuple[int, ...] | None, row_count: int) -> frozenset[int]:
    if not rows:
        return frozenset()
    invalid = [index for index in rows if index < 0 or index >= row_count]
    if invalid:
        valid = f"0..{row_count - 1}" if row_count else "（表格没有数据行）"
        raise RenderError(f"--highlight-rows 超出了数据行范围：{invalid}；有效范围是 {valid}")
    return frozenset(rows)


def render(
    markdown: str | None = None,
    *,
    table: Table | None = None,
    theme: str | Path | Theme = "notebook",
    width: int | None = None,
    height: int | None = None,
    scale: float | None = None,
    seed: int | None = None,
    highlight_rows: list[int] | tuple[int, ...] | None = None,
    font: str | Path | None = None,
    code_font: str | Path | None = None,
    latin_font: str | Path | None = None,
    transparent: bool = False,
    overrides: dict[str, Any] | None = None,
) -> Image.Image:
    """把 Markdown 表格渲染成 Pillow Image（RGBA）。"""
    if overrides and isinstance(theme, Theme):
        raise RenderError("传入 Theme 对象时不能再通过 overrides 覆盖，请改用 load_theme(..., overrides=...)")
    resolved_theme = theme if isinstance(theme, Theme) else load_theme(theme, overrides=overrides)

    data = table if table is not None else parse_table(markdown or "")
    effective_scale = float(scale if scale is not None else resolved_theme.render.scale)
    if effective_scale <= 0:
        raise RenderError("scale 必须大于 0")
    effective_seed = int(seed if seed is not None else resolved_theme.render.seed)

    base_dir = _base_dir(resolved_theme)
    heading_size = round(resolved_theme.fonts.heading_size * effective_scale)
    body_size = round(resolved_theme.fonts.body_size * effective_scale)
    code_size = round(resolved_theme.fonts.code_size * effective_scale)

    code_path = resolve_font_path(code_font or resolved_theme.fonts.code, base_dir=base_dir)
    body_path = resolve_font_path(font or resolved_theme.fonts.body, base_dir=base_dir)
    # 西文字体与代码字体是两件事：--code-font 只换代码字体，避免连带改掉正文西文
    latin_theme_font = latin_font or resolved_theme.fonts.latin or resolved_theme.fonts.code
    latin_path = resolve_font_path(latin_theme_font, base_dir=base_dir)
    # 西文字号单独可配：等宽字体横向偏宽，跟中文字号绑死会让英文串过长
    latin_body_size = round((resolved_theme.fonts.latin_size or resolved_theme.fonts.body_size) * effective_scale)
    latin_heading_size = round(
        (resolved_theme.fonts.latin_heading_size or resolved_theme.fonts.heading_size) * effective_scale
    )

    heading_measurer = build_measurer(
        regular=resolve_font_path(font or resolved_theme.fonts.heading, base_dir=base_dir),
        size=heading_size,
        code=code_path,
        code_size=code_size,
        latin=latin_path,
        latin_size=latin_heading_size,
    )
    body_measurer = build_measurer(
        regular=body_path,
        size=body_size,
        code=code_path,
        code_size=code_size,
        latin=latin_path,
        latin_size=latin_body_size,
    )

    canvas_width = round((width if width is not None else resolved_theme.canvas.width) * effective_scale)
    padding = resolved_theme.canvas
    padding_left = round(padding.padding_left * effective_scale)
    padding_right = round(padding.padding_right * effective_scale)
    padding_top = round(padding.padding_top * effective_scale)
    padding_bottom = round(padding.padding_bottom * effective_scale)
    if transparent and width is None:
        # 透明图是要贴到别人的版面里的，四周的大留白会变成多余空白，只留一点呼吸空间
        margin = round(TRANSPARENT_MARGIN * effective_scale)
        padding_left = padding_right = padding_top = padding_bottom = margin
    content_width = canvas_width - padding_left - padding_right
    if content_width < 200 * effective_scale:
        # 用户把画布调得很窄时，按比例收窄内边距而不是直接报错
        shrink = max(0.0, (canvas_width - 200 * effective_scale) / max(1, padding_left + padding_right))
        padding_left = round(padding_left * shrink)
        padding_right = round(padding_right * shrink)
        content_width = canvas_width - padding_left - padding_right
    if content_width <= 0:
        raise RenderError(f"画布宽度 {canvas_width}px 太窄，放不下任何内容")

    settings = LayoutSettings(
        padding_x=round(resolved_theme.spacing.cell_padding_x * effective_scale),
        padding_y=round(resolved_theme.spacing.cell_padding_y * effective_scale),
        header_padding_y=round(resolved_theme.spacing.header_padding_y * effective_scale),
        header_gap=round(resolved_theme.spacing.header_gap * effective_scale),
        widest_column_fit=resolved_theme.spacing.widest_column_fit,
        column_widths=resolved_theme.spacing.column_widths,
    )
    header_line_height = round(heading_size * resolved_theme.spacing.line_spacing)
    body_line_height = round(body_size * resolved_theme.spacing.line_spacing)

    layout = calculate_layout(
        data,
        header_measurer=heading_measurer,
        body_measurer=body_measurer,
        settings=settings,
        origin_x=padding_left,
        origin_y=padding_top,
        max_width=content_width,
        header_line_height=header_line_height,
        body_line_height=body_line_height,
    )

    fixed_height = height if height is not None else resolved_theme.canvas.height
    canvas_height = (
        round(fixed_height * effective_scale)
        if fixed_height is not None
        else padding_top + layout.height + padding_bottom
    )
    canvas_height = max(canvas_height, padding_top + layout.height + 1)

    plan = RenderPlan(
        canvas_size=(canvas_width, canvas_height),
        layout=layout,
        header_measurer=heading_measurer,
        body_measurer=body_measurer,
        highlighted_rows=_normalize_highlight_rows(highlight_rows, len(data.rows)),
        theme=resolved_theme,
        seed=effective_seed,
        scale=effective_scale,
        transparent=transparent,
    )
    return render_plan(plan)


def _format_of(path: Path, fmt: str | None) -> str:
    if fmt is not None:
        normalized = fmt.lower()
        if normalized not in SUPPORTED_FORMATS:
            raise RenderError(f"不支持的输出格式 {fmt!r}，只支持 {', '.join(SUPPORTED_FORMATS)}")
        return normalized
    suffix = path.suffix.lower().lstrip(".")
    return suffix if suffix in SUPPORTED_FORMATS else "png"


def encode_image(image: Image.Image, image_format: str = "png") -> bytes:
    """把渲染结果编码成字节；写文件和网页返回走同一套编码参数。"""
    normalized = image_format.lower()
    if normalized not in SUPPORTED_FORMATS:
        raise RenderError(f"不支持的输出格式 {image_format!r}，只支持 {', '.join(SUPPORTED_FORMATS)}")
    if normalized == "webp" and not features.check("webp"):
        raise RenderError("当前 Pillow 不支持 WebP 输出，请改用 --format png")

    buffer = io.BytesIO()
    if normalized == "webp":
        image.save(buffer, format="WEBP", quality=95, method=4)
    else:
        image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def render_to_file(
    markdown: str | None = None,
    *,
    output: str | Path,
    image_format: str | None = None,
    **kwargs: Any,
) -> Path:
    """渲染并写出文件，返回最终路径。"""
    image = render(markdown, **kwargs)
    path = Path(output).expanduser()
    fmt = _format_of(path, image_format)

    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix.lower() != f".{fmt}":
        path = path.with_suffix(f".{fmt}")

    path.write_bytes(encode_image(image, fmt))
    return path


__all__ = [
    "FontMissingError",
    "LayoutError",
    "RenderError",
    "ThemeValidationError",
    "encode_image",
    "render",
    "render_to_file",
]

"""md2image：把 Markdown 表格渲染成手绘笔记风格图片。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from PIL import Image

    from md2image.themes.loader import Theme

__all__ = ["available_themes", "render", "render_to_file"]


def render(
    markdown: str | None = None,
    *,
    theme: str | Any = "notebook",
    width: int | None = None,
    height: int | None = None,
    scale: float | None = None,
    seed: int | None = None,
    highlight_rows: list[int] | tuple[int, ...] | None = None,
    font: str | None = None,
    code_font: str | None = None,
    latin_font: str | None = None,
    transparent: bool = False,
    overrides: dict[str, Any] | None = None,
) -> Image.Image:
    """把 Markdown 表格渲染成 Pillow Image（RGBA）。详细参数见 rendering.engine.render。"""
    from md2image.rendering import engine

    return engine.render(
        markdown,
        theme=theme,
        width=width,
        height=height,
        scale=scale,
        seed=seed,
        highlight_rows=highlight_rows,
        font=font,
        code_font=code_font,
        latin_font=latin_font,
        transparent=transparent,
        overrides=overrides,
    )


def render_to_file(
    markdown: str | None = None,
    *,
    output: str | Any,
    image_format: str | None = None,
    **kwargs: Any,
) -> Any:
    """渲染并写出 PNG/WebP，返回最终文件路径。"""
    from md2image.rendering import engine

    return engine.render_to_file(markdown, output=output, image_format=image_format, **kwargs)


def available_themes() -> list[str]:
    from md2image.themes import loader

    return loader.available_themes()


def load_theme(name: str | Any = "notebook", *, overrides: dict[str, Any] | None = None) -> Theme:
    from md2image.themes import loader

    return loader.load_theme(name, overrides=overrides)

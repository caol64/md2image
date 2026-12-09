"""字体测量与绘制：同一行文字可能混用正文字体与等宽代码字体。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PIL import ImageFont

from md2image.rendering.fonts import warn_missing_glyphs


@dataclass(frozen=True)
class Face:
    font: ImageFont.FreeTypeFont

    @property
    def path(self) -> Path:
        # Pillow 的 FreeTypeFont.path 声明为 str | bytes | PathLike | BinaryIO，这里都可能是 str 路径
        raw = self.font.path
        return Path(raw.decode() if isinstance(raw, bytes) else str(raw))

    def measure(self, text: str) -> float:
        return self.font.getlength(text) if text else 0.0

    def ascent(self) -> int:
        return self.font.getmetrics()[0]

    def line_height(self) -> int:
        metrics = self.font.getmetrics()
        return metrics[0] + metrics[1]

    def warn_missing(self, text: str) -> None:
        warn_missing_glyphs(text, self.font)


PickFace = Callable[[bool], Face]
"""按 run 是否属于代码样式选择字体。"""


def draw_segment(
    draw,
    text: str,
    *,
    x: float,
    baseline: float,
    face: Face,
    color: tuple[int, int, int, int],
) -> None:
    """按基线绘制，不同字体的 ascent 不同，用基线对齐才不会上下跳。"""
    draw.text((x, baseline - face.ascent()), text, font=face.font, fill=color)

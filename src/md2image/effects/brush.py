"""笔刷高亮：不规则边缘的色块，用在重点行文字下层。"""

from __future__ import annotations

import random

from PIL import Image, ImageDraw


def brush_highlight(
    size: tuple[int, int],
    *,
    color: tuple[int, int, int, int],
    irregularity: float,
    rng: random.Random,
    band_height: int,
    feather: int = 6,
) -> Image.Image:
    """生成一块横向笔刷。

    做法是沿 x 方向切成很多竖条，每条在上下边界各自抖动、再叠加一点透明度起伏，
    比直接画多边形更像一笔记上去的色块。
    """
    width, height = max(1, size[0]), max(1, size[1])
    if width <= 1 or height <= 1:
        return Image.new("RGBA", (width, height), (0, 0, 0, 0))

    center = height / 2
    half = min(band_height / 2, height / 2 - 1)
    # 竖条要足够宽，抖动才会形成"毛边"而不是细齿；同时把抖动做成平滑噪声
    stripe = max(6, width // 90)
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    drift = 0.0
    x = 0
    while x < width:
        # 两端收窄，中段饱满，模拟落笔与收笔
        edge_fade = min(1.0, min(x, width - x) / max(1.0, irregularity * 6))
        drift = drift * 0.65 + rng.uniform(-irregularity, irregularity) * 0.35
        local_half = half * (0.72 + 0.28 * edge_fade)
        top = center - local_half - drift
        bottom = center + local_half - drift * 0.6
        alpha = int(color[3] * (0.94 + rng.uniform(-0.03, 0.03)))
        draw.rectangle((x, top, x + stripe, bottom), fill=(*color[:3], max(0, min(255, alpha))))
        x += stripe

    if feather > 0:
        from PIL import ImageFilter

        # 横向多模糊一点、纵向少一点：笔触边缘毛糙但不上下一撮一撮
        layer = layer.filter(ImageFilter.GaussianBlur(feather / 2.5))
        alpha = layer.getchannel("A").filter(ImageFilter.GaussianBlur(feather / 6))
        layer.putalpha(alpha)
    return layer

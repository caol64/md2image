"""纸张背景：暖白底 + 细噪声，可选贴图。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops

from md2image.commons.colors import parse_color
from md2image.effects.noise import noise_layer


def paper_background(
    size: tuple[int, int],
    *,
    color: str,
    noise: float,
    seed: int,
    texture: Path | None = None,
) -> Image.Image:
    """生成不透明纸张底。纹理以低强度叠加在底色上，不改变整体明度。"""
    width, height = max(1, size[0]), max(1, size[1])
    base = Image.new("RGB", (width, height), parse_color(color)[:3])

    if noise > 0:
        grain = noise_layer((width, height), amplitude=noise, seed=seed, stream="paper")
        # 以 128 为中点做加减而不是乘法混合，避免低明度纸张整体发灰
        base = ImageChops.add(base, grain.convert("RGB"), scale=1.0, offset=-128)

    if texture is not None and texture.exists():
        tile = Image.open(texture).convert("RGB")
        canvas = Image.new("RGB", (width, height))
        for y in range(0, height, tile.height):
            for x in range(0, width, tile.width):
                canvas.paste(tile, (x, y))
        base = Image.blend(base, canvas, 0.08)

    return base.convert("RGBA")

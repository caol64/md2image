"""确定性噪声：同一 seed 必须给出同一张噪声图。"""

from __future__ import annotations

import random

from PIL import Image


def noise_layer(
    size: tuple[int, int],
    *,
    amplitude: float,
    seed: int,
    stream: str = "noise",
) -> Image.Image:
    """灰度噪声图，灰度值在 128±amplitude 之间波动，供纸背景叠加。

    每个像素都取独立随机数，但逐像素 putdata 在 1400px 画布上足够快（约 10ms），
    用整块方块取样会让纸面出现肉眼可见的格子，不如直接放弃。
    """
    width, height = max(1, size[0]), max(1, size[1])
    if amplitude <= 0:
        return Image.new("L", (width, height), 128)

    rng = random.Random(f"{seed}:{stream}")
    low = 128 - int(round(amplitude))
    high = 128 + int(round(amplitude))

    layer = Image.new("L", (width, height))
    layer.putdata([rng.randint(low, high) for _ in range(width * height)])
    return layer

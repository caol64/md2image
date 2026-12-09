"""颜色解析：把主题里的十六进制颜色转成 Pillow 需要的 RGBA 元组。"""

from __future__ import annotations

import re

_HEX = re.compile(r"^#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


class ColorError(ValueError):
    """颜色字符串不合法。"""


def parse_color(value: str) -> tuple[int, int, int, int]:
    """`#RGB` / `#RRGGBB` / `#RRGGBBAA` → (r, g, b, a)。"""
    match = _HEX.match(value.strip())
    if match is None:
        raise ColorError(f"无法解析颜色 {value!r}，应为 #RGB、#RRGGBB 或 #RRGGBBAA")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(char * 2 for char in digits)
    if len(digits) == 6:
        digits += "ff"
    return (
        int(digits[0:2], 16),
        int(digits[2:4], 16),
        int(digits[4:6], 16),
        int(digits[6:8], 16),
    )


def with_alpha(color: tuple[int, int, int, int], alpha: float) -> tuple[int, int, int, int]:
    """按 0..1 的不透明度重设 alpha 通道。"""
    clamped = max(0.0, min(1.0, alpha))
    return (color[0], color[1], color[2], round(clamped * 255))

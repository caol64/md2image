"""手绘直线：轻微弯曲 + 端点扰动，但不影响表格结构的可读性。"""

from __future__ import annotations

import random

from PIL import Image, ImageDraw


def _wobble_points(start: float, end: float, *, rng: random.Random, irregularity: float) -> list[float]:
    """沿主方向切成若干段，每段端点随机抖动；首尾两端抖动减半，保证线条基本对齐。"""
    length = end - start
    segments = max(2, min(7, int(abs(length) / 180) + 2))
    points: list[float] = []
    for index in range(segments + 1):
        position = start + length * index / segments
        if index in (0, segments):
            points.append(position + rng.uniform(-irregularity, irregularity) * 0.5)
        else:
            points.append(position + rng.uniform(-irregularity, irregularity))
    return points


def draw_horizontal_rule(
    layer: Image.Image,
    *,
    x0: float,
    x1: float,
    y: float,
    width: int,
    color: tuple[int, int, int, int],
    irregularity: float,
    rng: random.Random,
) -> None:
    """横线：沿 x 方向分段，端点做 ±irregularity 的纵向抖动。"""
    draw = ImageDraw.Draw(layer)
    xs = _wobble_points(x0, x1, rng=rng, irregularity=irregularity)
    points = [(x, y + rng.uniform(-irregularity, irregularity)) for x in xs]
    draw.line(points, fill=color, width=width, joint="curve")
    for x, point_y in (points[0], points[-1]):
        radius = width / 2
        draw.ellipse((x - radius, point_y - radius, x + radius, point_y + radius), fill=color)


def draw_vertical_rule(
    layer: Image.Image,
    *,
    x: float,
    y0: float,
    y1: float,
    width: int,
    color: tuple[int, int, int, int],
    irregularity: float,
    rng: random.Random,
) -> None:
    """竖线：沿 y 方向分段，端点做 ±irregularity 的横向抖动。"""
    draw = ImageDraw.Draw(layer)
    ys = _wobble_points(y0, y1, rng=rng, irregularity=irregularity)
    points = [(x + rng.uniform(-irregularity, irregularity), y) for y in ys]
    draw.line(points, fill=color, width=width, joint="curve")
    for point_x, y in (points[0], points[-1]):
        radius = width / 2
        draw.ellipse((point_x - radius, y - radius, point_x + radius, y + radius), fill=color)

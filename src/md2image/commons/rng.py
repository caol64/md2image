"""确定性随机源：同 seed 必须复现同一次渲染。"""

from __future__ import annotations

import random


def derive_rng(seed: int, stream: str) -> random.Random:
    """按用途派生独立随机源，避免某个效果消耗的随机数影响另一个效果。"""
    return random.Random(f"{seed}:{stream}")

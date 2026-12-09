"""渲染链路共用的基础工具：确定性随机数、颜色换算。"""

from md2image.commons.colors import parse_color
from md2image.commons.rng import derive_rng

__all__ = ["derive_rng", "parse_color"]

"""主题配置：从 YAML 载入、校验、按优先级合并覆盖。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from md2image.commons.colors import ColorError, parse_color

THEMES_DIR = Path(__file__).resolve().parent
BUILTIN_THEMES = ("notebook", "minimalist", "notebook-light")

BACKGROUND_EFFECTS = {"paper"}
GRID_EFFECTS = {"handdrawn", "straight"}
HIGHLIGHT_EFFECTS = {"brush", "none"}


class ThemeValidationError(ValueError):
    """主题配置不合法。未知效果直接报错，不允许静默退化。"""


@dataclass(frozen=True, slots=True)
class FontConfig:
    heading: str
    body: str
    code: str
    heading_size: int
    body_size: int
    code_size: int
    # 西文（拉丁字母、数字、半角符号）单独一套字体；为空时中英统一用 body
    latin: str | None = None
    latin_size: int | None = None
    latin_heading: str | None = None
    latin_heading_size: int | None = None


@dataclass(frozen=True, slots=True)
class CanvasConfig:
    width: int
    height: int | None
    padding_top: int
    padding_right: int
    padding_bottom: int
    padding_left: int


@dataclass(frozen=True, slots=True)
class SpacingConfig:
    cell_padding_x: int
    cell_padding_y: int
    header_padding_y: int
    header_gap: int
    line_spacing: float
    widest_column_fit: float
    column_widths: tuple[float, ...] | None = None


@dataclass(frozen=True, slots=True)
class GridConfig:
    effect: str
    header_color: str
    header_width: float
    row_color: str
    row_width: float
    column_color: str
    column_width: float
    irregularity: float


@dataclass(frozen=True, slots=True)
class HighlightConfig:
    effect: str
    color: str
    opacity: float
    irregularity: float
    bleed_x: int
    bleed_y: int


@dataclass(frozen=True, slots=True)
class BackgroundConfig:
    effect: str
    color: str
    noise: float
    texture: Path | None


@dataclass(frozen=True, slots=True)
class RenderConfig:
    scale: float
    seed: int


@dataclass(frozen=True, slots=True)
class Theme:
    name: str
    description: str
    source: Path | None
    fonts: FontConfig
    text_color: str
    canvas: CanvasConfig
    spacing: SpacingConfig
    grid: GridConfig
    highlight: HighlightConfig
    background: BackgroundConfig
    render: RenderConfig
    raw: dict[str, Any] = field(default_factory=dict, repr=False)


_DEFAULTS: dict[str, Any] = {
    "name": "untitled",
    "description": "",
    "canvas": {
        "background": "#F5F0E4",
        "width": 1400,
        "height": None,
        "padding": {"top": 80, "right": 80, "bottom": 80, "left": 80},
    },
    "typography": {
        "heading": {"font": "ZCOOLKuaiLe-Regular.ttf", "size": 58},
        "body": {"font": "ZCOOLKuaiLe-Regular.ttf", "size": 50},
        # 行内代码用 Regular：手写体正文里的代码片段靠底色区分，再加粗会过重
        "code": {"font": "JetBrainsMono-Regular.ttf", "size": 44},
        # 西文用 Bold：ZCOOL 的笔画偏重，Regular 的等宽字放旁边显得发虚
        "latin": {"font": "JetBrainsMono-Bold.ttf", "size": 46},
        "color": "#1A1A16",
        "line_spacing": 1.25,
    },
    "spacing": {
        "cell_padding_x": 22,
        "cell_padding_y": 20,
        "header_padding_y": 24,
        "header_gap": 12,
        "widest_column_fit": 0.55,
        "column_widths": None,
    },
    "table": {
        "grid": {
            "effect": "handdrawn",
            "header_color": "#2A2A26",
            "header_width": 4.0,
            "row_color": "#8C8C84",
            "row_width": 2.5,
            "column_color": "#2A2A26",
            "column_width": 3.0,
            "irregularity": 1.5,
        },
        "highlight": {
            "effect": "brush",
            "color": "#B1BAAD",
            "opacity": 0.92,
            "irregularity": 5.0,
            "bleed_x": 24,
            "bleed_y": 6,
        },
    },
    "background": {"effect": "paper", "noise": 2.0, "texture": None},
    "render": {"scale": 1.0, "seed": 42},
}

_KNOWN_KEYS = {
    "name",
    "description",
    "canvas",
    "typography",
    "spacing",
    "table",
    "background",
    "render",
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any], path: str = "") -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        where = f"{path}.{key}" if path else key
        if isinstance(value, dict):
            existing = result.get(key)
            if not isinstance(existing, dict):
                raise ThemeValidationError(f"配置项 {where} 应该是映射")
            result[key] = _deep_merge(existing, value, where)
        else:
            result[key] = value
    return result


def _require(mapping: dict[str, Any], dotted: str) -> Any:
    current: Any = mapping
    for part in dotted.split("."):
        if not isinstance(current, dict) or part not in current:
            raise ThemeValidationError(f"主题配置缺少必填项：{dotted}")
        current = current[part]
    return current


def _as_int(value: Any, where: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThemeValidationError(f"{where} 必须是数字，实际是 {value!r}")
    number = int(round(value))
    if number < minimum:
        raise ThemeValidationError(f"{where} 不能小于 {minimum}，实际是 {value!r}")
    return number


def _as_float(value: Any, where: str, *, minimum: float = 0.0) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ThemeValidationError(f"{where} 必须是数字，实际是 {value!r}")
    if value < minimum:
        raise ThemeValidationError(f"{where} 不能小于 {minimum}，实际是 {value!r}")
    return float(value)


def _as_color(value: Any, where: str) -> str:
    if not isinstance(value, str):
        raise ThemeValidationError(f"{where} 必须是颜色字符串，实际是 {value!r}")
    try:
        parse_color(value)
    except ColorError as error:
        raise ThemeValidationError(f"{where}：{error}") from error
    return value


def _as_enum(value: Any, allowed: set[str], where: str) -> str:
    if value not in allowed:
        options = "、".join(sorted(allowed))
        raise ThemeValidationError(f"{where} 只支持 {options}，实际是 {value!r}")
    return str(value)


def _build(data: dict[str, Any], source: Path | None) -> Theme:
    unknown = set(data) - _KNOWN_KEYS
    if unknown:
        raise ThemeValidationError(f"主题里有未知配置项：{', '.join(sorted(unknown))}")

    canvas_raw = _require(data, "canvas")
    typography = _require(data, "typography")
    spacing = _require(data, "spacing")
    grid_raw = _require(data, "table.grid")
    highlight_raw = _require(data, "table.highlight")
    background_raw = _require(data, "background")
    render_raw = _require(data, "render")

    column_widths = spacing.get("column_widths")
    if column_widths is not None:
        if not isinstance(column_widths, (list, tuple)) or not column_widths:
            raise ThemeValidationError("spacing.column_widths 必须是非空的比例列表，例如 [36, 32, 32]")
        ratios = tuple(_as_float(value, "spacing.column_widths", minimum=0.0) for value in column_widths)
        if sum(ratios) <= 0:
            raise ThemeValidationError("spacing.column_widths 之和必须大于 0")
    else:
        ratios = None

    texture = background_raw.get("texture")
    texture_path = None
    if texture is not None:
        candidate = Path(str(texture)).expanduser()
        if not candidate.is_absolute() and source is not None:
            candidate = (source.parent / candidate).resolve()
        texture_path = candidate

    latin_raw = typography.get("latin") or {}
    latin_font = None if not latin_raw.get("font") else str(latin_raw["font"])
    latin_size = None
    if latin_raw.get("size") is not None:
        latin_size = _as_int(latin_raw["size"], "typography.latin.size", minimum=1)

    padding = _require(canvas_raw, "padding")
    height = canvas_raw.get("height")
    return Theme(
        name=str(data.get("name", "untitled")),
        description=str(data.get("description", "")),
        source=source,
        fonts=FontConfig(
            heading=str(_require(typography, "heading.font")),
            body=str(_require(typography, "body.font")),
            code=str(_require(typography, "code.font")),
            heading_size=_as_int(_require(typography, "heading.size"), "typography.heading.size", minimum=1),
            body_size=_as_int(_require(typography, "body.size"), "typography.body.size", minimum=1),
            code_size=_as_int(_require(typography, "code.size"), "typography.code.size", minimum=1),
            latin=latin_font,
            latin_size=latin_size,
            latin_heading=latin_font,
            latin_heading_size=latin_size,
        ),
        text_color=_as_color(_require(typography, "color"), "typography.color"),
        canvas=CanvasConfig(
            width=_as_int(_require(canvas_raw, "width"), "canvas.width", minimum=1),
            height=None if height in (None, "auto") else _as_int(height, "canvas.height", minimum=1),
            padding_top=_as_int(_require(padding, "top"), "canvas.padding.top"),
            padding_right=_as_int(_require(padding, "right"), "canvas.padding.right"),
            padding_bottom=_as_int(_require(padding, "bottom"), "canvas.padding.bottom"),
            padding_left=_as_int(_require(padding, "left"), "canvas.padding.left"),
        ),
        spacing=SpacingConfig(
            cell_padding_x=_as_int(_require(spacing, "cell_padding_x"), "spacing.cell_padding_x"),
            cell_padding_y=_as_int(_require(spacing, "cell_padding_y"), "spacing.cell_padding_y"),
            header_padding_y=_as_int(
                _require(spacing, "header_padding_y") if "header_padding_y" in spacing else spacing["cell_padding_y"],
                "spacing.header_padding_y",
            ),
            header_gap=_as_int(spacing.get("header_gap", _DEFAULTS["spacing"]["header_gap"]), "spacing.header_gap"),
            line_spacing=_as_float(_require(typography, "line_spacing"), "typography.line_spacing", minimum=0.5),
            widest_column_fit=_as_float(
                spacing.get("widest_column_fit", _DEFAULTS["spacing"]["widest_column_fit"]),
                "spacing.widest_column_fit",
                minimum=0.1,
            ),
            column_widths=ratios,
        ),
        grid=GridConfig(
            effect=_as_enum(grid_raw.get("effect"), GRID_EFFECTS, "table.grid.effect"),
            header_color=_as_color(_require(grid_raw, "header_color"), "table.grid.header_color"),
            header_width=_as_float(_require(grid_raw, "header_width"), "table.grid.header_width"),
            row_color=_as_color(_require(grid_raw, "row_color"), "table.grid.row_color"),
            row_width=_as_float(_require(grid_raw, "row_width"), "table.grid.row_width"),
            column_color=_as_color(_require(grid_raw, "column_color"), "table.grid.column_color"),
            column_width=_as_float(_require(grid_raw, "column_width"), "table.grid.column_width"),
            irregularity=_as_float(_require(grid_raw, "irregularity"), "table.grid.irregularity"),
        ),
        highlight=HighlightConfig(
            effect=_as_enum(highlight_raw.get("effect"), HIGHLIGHT_EFFECTS, "table.highlight.effect"),
            color=_as_color(_require(highlight_raw, "color"), "table.highlight.color"),
            opacity=_as_float(_require(highlight_raw, "opacity"), "table.highlight.opacity"),
            irregularity=_as_float(_require(highlight_raw, "irregularity"), "table.highlight.irregularity"),
            bleed_x=_as_int(_require(highlight_raw, "bleed_x"), "table.highlight.bleed_x"),
            bleed_y=_as_int(_require(highlight_raw, "bleed_y"), "table.highlight.bleed_y"),
        ),
        background=BackgroundConfig(
            effect=_as_enum(background_raw.get("effect"), BACKGROUND_EFFECTS, "background.effect"),
            color=_as_color(_require(canvas_raw, "background"), "canvas.background"),
            noise=_as_float(_require(background_raw, "noise"), "background.noise"),
            texture=texture_path,
        ),
        render=RenderConfig(
            scale=_as_float(_require(render_raw, "scale"), "render.scale", minimum=0.1),
            seed=_as_int(_require(render_raw, "seed"), "render.seed", minimum=0),
        ),
        raw=data,
    )


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except OSError as error:
        raise ThemeValidationError(f"无法读取主题文件 {path}：{error}") from error
    except yaml.YAMLError as error:
        raise ThemeValidationError(f"主题文件 {path} 不是合法 YAML：{error}") from error
    if not isinstance(loaded, dict):
        raise ThemeValidationError(f"主题文件 {path} 的顶层必须是映射")
    return loaded


def available_themes() -> list[str]:
    return [name for name in BUILTIN_THEMES if (THEMES_DIR / name / "theme.yaml").exists()]


def _resolve_theme_path(name_or_path: str | Path) -> Path:
    candidate = Path(name_or_path).expanduser()
    if candidate.exists():
        return candidate if candidate.is_file() else candidate / "theme.yaml"
    builtin = THEMES_DIR / str(name_or_path) / "theme.yaml"
    if builtin.exists():
        return builtin
    options = "、".join(available_themes()) or "（无）"
    raise ThemeValidationError(f"找不到主题 {name_or_path!r}；可用主题：{options}")


def theme_from_mapping(overrides: dict[str, Any] | None = None, *, base: str | Path = "notebook") -> Theme:
    """以内置默认值为底，叠加某个主题再用用户覆盖，得到最终主题。"""
    path = _resolve_theme_path(base)
    if overrides:
        _reject_unknown_keys(overrides, "配置覆盖")
    merged = _deep_merge(_DEFAULTS, _read_yaml(path))
    if overrides:
        merged = _deep_merge(merged, overrides)
    return _build(merged, source=path)


def _reject_unknown_keys(mapping: dict[str, Any], where: str) -> None:
    unknown = set(mapping) - _KNOWN_KEYS
    if unknown:
        raise ThemeValidationError(f"{where} 里有未知配置项：{', '.join(sorted(unknown))}")


def load_theme(name_or_path: str | Path = "notebook", *, overrides: dict[str, Any] | None = None) -> Theme:
    path = _resolve_theme_path(name_or_path)
    if overrides:
        _reject_unknown_keys(overrides, "配置覆盖")
    merged = _deep_merge(_DEFAULTS, _read_yaml(path))
    if overrides:
        merged = _deep_merge(merged, overrides)
    return _build(merged, source=path)

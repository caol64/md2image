"""字体加载：正文走 ZCOOL KuaiLe，行内代码走等宽字体。"""

from __future__ import annotations

import warnings
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

PACKAGE_NAME = "md2image"
# 字体随 wheel 分发（pip 安装时唯一能找到的副本），位于包内 assets/fonts
PACKAGE_FONTS_ENTRY = "assets/fonts"
# 源码树根目录的 fonts/（与包内那份内容相同，方便开发时直接替换对比）
SOURCE_TREE_FONTS_DIR = Path(__file__).resolve().parents[3] / "fonts"

BODY_FONT_FILENAME = "ZCOOLKuaiLe-Regular.ttf"
CODE_FONT_FILENAME = "JetBrainsMono-Regular.ttf"

FETCH_HINT = "字体随包分发，缺失说明安装不完整：请重新安装 markdown-to-image"
FALLBACK_HINT = "或用 --font / 主题的 typography.*.font 指定其他字体"


def bundled_fonts_dir() -> Path | None:
    """找包内字体目录；源码树里没有时回落到仓库根的 fonts/。"""
    try:
        from importlib.resources import files

        candidate = Path(str(files(PACKAGE_NAME) / PACKAGE_FONTS_ENTRY))
        if candidate.is_dir():
            return candidate
    except (ImportError, ModuleNotFoundError, TypeError):
        pass
    if SOURCE_TREE_FONTS_DIR.is_dir():
        return SOURCE_TREE_FONTS_DIR
    return None


class FontMissingError(FileNotFoundError):
    """所需的字体文件不存在，或无法作为字体打开。"""


@dataclass(frozen=True)
class FontSpec:
    path: Path
    size: int


def resolve_font_path(name: str | Path, *, base_dir: Path | None = None) -> Path:
    """字体名可以是绝对路径、相对当前目录的路径、相对主题文件的路径，或随包分发的字体文件名。"""
    candidate = Path(name).expanduser()
    if candidate.is_absolute():
        return candidate
    # 相对当前目录能命中时直接用，避免 `fonts/xxx.ttf` 被拼成 `fonts/fonts/xxx.ttf`
    if candidate.exists():
        return candidate.resolve()
    if base_dir is not None and (base_dir / candidate).exists():
        return (base_dir / candidate).resolve()
    bundled = bundled_fonts_dir()
    if bundled is not None:
        return (bundled / candidate).resolve()
    return candidate.resolve()


@lru_cache(maxsize=128)
def _load(path: Path, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(str(path), size)
    except OSError as error:
        raise FontMissingError(f"无法加载字体 {path}：{error}。{FETCH_HINT}，{FALLBACK_HINT}") from error


@lru_cache(maxsize=128)
def load_font(spec: FontSpec) -> ImageFont.FreeTypeFont:
    """载入字体；结果按 (路径, 字号) 缓存，避免每格重复解析字体文件。"""
    if not spec.path.exists():
        raise FontMissingError(f"缺少字体文件 {spec.path}。{FETCH_HINT}，{FALLBACK_HINT}")
    return _load(spec.path.resolve(), spec.size)


check_font_available = load_font


# --- 缺字检测 -------------------------------------------------------------
# ZCOOL KuaiLe 对 cmap 之外的字符没有可区分的 .notdef（每个缺字都画成同一个方块），
# 所以只能读 cmap 判断，不能靠"有没有墨迹"。cmap 解析只在首次检查某个字体时发生一次。


@lru_cache(maxsize=32)
def font_codepoints(path: Path) -> frozenset[int]:
    try:
        from fontTools.ttLib import TTFont

        with TTFont(str(path), lazy=True) as parsed:
            return frozenset(parsed.getBestCmap() or {})
    except ImportError:  # fontTools 只是开发期依赖，缺失时退化为不检查缺字
        return frozenset()
    except Exception:  # noqa: BLE001 - 字体解析失败同样退化为不检查，不阻断渲染
        return frozenset()


def _font_path(font: ImageFont.FreeTypeFont) -> str:
    """Pillow 的 FreeTypeFont.path 类型宽泛，统一成字符串路径。"""
    raw = font.path
    if isinstance(raw, bytes):
        return raw.decode()
    return str(raw)


def glyph_available(font: ImageFont.FreeTypeFont, char: str) -> bool:
    if char.isspace():
        return True
    coverage = font_codepoints(Path(_font_path(font)))
    return not coverage or ord(char) in coverage


_WARNED: set[tuple[str, str]] = set()


def warn_missing_glyphs(text: str, font: ImageFont.FreeTypeFont) -> None:
    """缺字按 (字体, 字符) 去重告警，避免同一行反复刷屏。"""
    path = _font_path(font)
    missing = [char for char in dict.fromkeys(text) if (path, char) not in _WARNED and not glyph_available(font, char)]
    if not missing:
        return
    for char in missing:
        _WARNED.add((path, char))
    sample = "".join(missing[:10])
    warnings.warn(
        f"{Path(path).name} 缺少 {len(missing)} 个字形，将渲染成方块：{sample!r}。可换用覆盖更全的字体",
        stacklevel=2,
    )


def reset_missing_glyph_warnings() -> None:
    """测试用：让进程内后续渲染重新告警。"""
    _WARNED.clear()

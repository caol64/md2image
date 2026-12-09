"""行内折行：中英混排、中文避头尾、粗斜体与代码样式片段保留。"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from pathlib import Path

from md2image.rendering.fonts import FontSpec, load_font
from md2image.rendering.typeface import Face
from md2image.table.model import Cell, TextRun

# 不能出现在行首的标点（避头），以及不能出现在行尾的标点（避尾）。
_NO_LINE_START = frozenset("，。、；：！？）〕］｝》」』〉】”’%.,;:!?)]}")
_NO_LINE_END = frozenset("（〔［｛《「『〈【“‘([{")
# 超长单词硬切时允许在这些字符之后断开
_SOFT_BREAK_AFTER = frozenset("-/·_")


@dataclass(frozen=True, slots=True)
class StyledChar:
    char: str
    bold: bool = False
    italic: bool = False
    code: bool = False


@dataclass(frozen=True, slots=True)
class LineSegment:
    text: str
    bold: bool = False
    italic: bool = False
    code: bool = False
    # 行尾的单个空格在排版时可以吸收成一个更窄的间隙（与浏览器吃行尾空格同理）
    shrinkable: bool = False


def _is_cjk(char: str) -> bool:
    codepoint = ord(char)
    return (
        0x2E80 <= codepoint <= 0x9FFF
        or 0xF900 <= codepoint <= 0xFAFF
        or 0x3000 <= codepoint <= 0x303F
        or 0xFF00 <= codepoint <= 0xFF60
    )


def _is_word_char(char: str) -> bool:
    """拉丁字母、数字、组合符号算"词内字符"；CJK 与标点都是天然的断点。"""
    if char.isspace() or _is_cjk(char):
        return False
    return unicodedata.category(char)[0] not in {"P", "S", "Z", "C"}


def styled_chars(runs: list[TextRun]) -> list[StyledChar]:
    return [StyledChar(char, run.bold, run.italic, run.code) for run in runs for char in run.text]


def tokenize(chars: list[StyledChar]) -> list[list[StyledChar]]:
    """切成折行的最小单位：CJK 单字、拉丁单词、单个标点；空白单独成 token。"""
    tokens: list[list[StyledChar]] = []
    for item in chars:
        char = item.char
        if char.isspace():
            tokens.append([item])
            continue
        if tokens and tokens[-1][0].char.isspace():
            tokens.append([item])
            continue
        if tokens:
            last = tokens[-1][-1].char
            if _is_word_char(char) and _is_word_char(last) and last not in _SOFT_BREAK_AFTER:
                tokens[-1].append(item)
                continue
        tokens.append([item])
    return tokens


def _segments(line: list[StyledChar]) -> list[LineSegment]:
    segments: list[LineSegment] = []
    for index, item in enumerate(line):
        is_tail_space = index == len(line) - 1 and item.char.isspace()
        if is_tail_space:
            segments.append(LineSegment(item.char, item.bold, item.italic, item.code, shrinkable=True))
            continue
        if segments and (segments[-1].bold, segments[-1].italic, segments[-1].code) == (
            item.bold,
            item.italic,
            item.code,
        ):
            previous = segments[-1]
            segments[-1] = LineSegment(previous.text + item.char, item.bold, item.italic, item.code)
        else:
            segments.append(LineSegment(item.char, item.bold, item.italic, item.code))
    return [segment for segment in segments if segment.text]


class TextMeasurer:
    """按"字符类别 × 行内样式"选字体并测量；测量与绘制共用同一套选择逻辑。

    中文标点走中文字体，拉丁字母/数字/半角符号走西文（等宽）字体，
    行内代码一律走代码字体。西文字体未配置时全部退回到中文字体，即旧行为。
    """

    def __init__(
        self,
        faces: dict[bool, Face],
        regular: Face,
        code: Face,
        latin_faces: dict[bool, Face] | None = None,
    ) -> None:
        self._faces = faces
        self._regular = regular
        self._code = code
        self._latin_faces = latin_faces

    def face_for(self, *, bold: bool = False, italic: bool = False, code: bool = False) -> Face:
        """中文侧的字体（也用于没有配置西文字体时的回落）。"""
        if code:
            return self._code
        return self._faces.get(bold, self._regular)

    def face_for_char(self, char: str, *, bold: bool = False, italic: bool = False, code: bool = False) -> Face:
        if code or self._latin_faces is None or _is_cjk(char):
            return self.face_for(bold=bold, italic=italic, code=code)
        return self._latin_faces.get(bold, self._latin_faces[False])

    def measure_text(self, text: str, *, bold: bool = False, italic: bool = False, code: bool = False) -> float:
        """按字符分派字体后累加宽度；同行混排就是靠它保证测量与绘制一致。"""
        if self._latin_faces is None:
            return self.face_for(bold=bold, italic=italic, code=code).measure(text)
        total = 0.0
        for char in text:
            total += self.face_for_char(char, bold=bold, italic=italic, code=code).measure(char)
        return total

    # 旧名字保留为别名，避免调用方两套 API 并存
    width = measure_text

    def advance(self, item: StyledChar) -> float:
        return self.face_for_char(item.char, bold=item.bold, italic=item.italic, code=item.code).measure(item.char)

    def token_width(self, token: list[StyledChar]) -> float:
        return sum(self.advance(item) for item in token)

    def line_width(self, line: list[StyledChar]) -> float:
        return sum(self.advance(item) for item in line)

    def line_metrics(self) -> tuple[int, int]:
        """行盒上下高度取两套字体的最大值，否则混排行里的中文会被裁切。"""
        faces = list(self._faces.values()) + list((self._latin_faces or {}).values())
        ascent = max(face.ascent() for face in faces)
        descent = max(face.line_height() - face.ascent() for face in faces)
        return ascent, descent


def build_measurer(
    *,
    regular: Path,
    size: int,
    bold: Path | None = None,
    italic: Path | None = None,
    code: Path | None = None,
    code_size: int | None = None,
    latin: Path | None = None,
    latin_size: int | None = None,
) -> TextMeasurer:
    """按主题的字体配置组装测量器；未配置的字体回落到正文字体。"""
    regular_face = Face(load_font(FontSpec(regular, size)))
    faces = {False: regular_face}
    if bold is not None:
        faces[True] = Face(load_font(FontSpec(bold, size)))
    if italic is not None:
        faces.setdefault(True, Face(load_font(FontSpec(italic, size))))
    code_face = Face(load_font(FontSpec(code or regular, code_size or size)))

    latin_faces = None
    if latin is not None:
        latin_face = Face(load_font(FontSpec(latin, latin_size or size)))
        latin_faces = {False: latin_face}
        if bold is not None:
            latin_faces[True] = latin_face

    return TextMeasurer(faces, regular_face, code_face, latin_faces)


def _hard_split(token: list[StyledChar], measurer: TextMeasurer, max_width: float) -> list[list[StyledChar]]:
    """单个 token 比整列还宽时按字符硬切，保证绝不溢出。"""
    pieces: list[list[StyledChar]] = []
    current: list[StyledChar] = []
    current_width = 0.0
    for item in token:
        advance = measurer.advance(item)
        if current and current_width + advance > max_width:
            pieces.append(current)
            current = [item]
            current_width = advance
        else:
            current.append(item)
            current_width += advance
    if current:
        pieces.append(current)
    return pieces


def wrap_cell(cell: Cell, measurer: TextMeasurer, max_width: float) -> list[list[LineSegment]]:
    """把单元格折成若干行；每行是若干同样式片段。

    算法是单向贪心，**从不回退**：每个 token 只被消费一次，因此一定终止
    （早先的回退式实现会在"标点紧跟超长单词"时原地打转）。
    避头尾在"断行这一刻"处理：断行前先看行尾，把不该落单的 token 一起带到下一行。
    """
    if max_width <= 0:
        raise ValueError("可用宽度必须大于 0")

    chars = styled_chars(cell.content)
    if not chars:
        return [[]]

    tokens = tokenize(chars)
    lines: list[list[StyledChar]] = []
    line: list[StyledChar] = []
    line_width = 0.0
    index = 0

    def push(char_list: list[StyledChar]) -> None:
        """收行时去掉行尾空白，免得对齐时右缘多出一块空隙。"""
        trimmed = list(char_list)
        while trimmed and trimmed[-1].char.isspace():
            trimmed.pop()
        if trimmed:
            lines.append(trimmed)

    while index < len(tokens):
        token = tokens[index]

        if token[0].char.isspace():
            if line and line_width + measurer.token_width(token) < max_width:
                line.extend(token)
                line_width += measurer.token_width(token)
            index += 1
            continue

        token_width = measurer.token_width(token)

        if token_width > max_width:
            # 单个词比整行还宽：按字符硬切，前几片直接成行
            push(line)
            line = []
            line_width = 0.0
            pieces = _hard_split(token, measurer, max_width)
            for piece in pieces[:-1]:
                push(piece)
            line = pieces[-1]
            line_width = measurer.token_width(line)
            index += 1
            continue

        if line_width + token_width <= max_width:
            line.extend(token)
            line_width += token_width
            index += 1
            continue

        # 放不下，要断行。先做避头尾修正：
        # 1) 行尾是避尾标点（左括号等）→ 带到下一行，跟后面的内容同排
        # 2) 当前 token 是避头标点（右括号等）→ 连同行尾那个 token 一起带到下一行
        carry: list[StyledChar] = []
        if line and line[-1].char in _NO_LINE_END:
            carry = [line.pop()]
            line_width = measurer.token_width(line)
        while line and token[0].char in _NO_LINE_START:
            carry = [line.pop(), *carry]
            line_width = measurer.token_width(line)
            break  # 只挪一个 token；挪多了反而破坏可读性

        push(line)
        line = [*carry, *token]
        line_width = measurer.token_width(line)
        index += 1

        # carry + token 仍超宽时，下一轮会自然进入"硬切"或"再次断行"分支
        if line_width > max_width:
            push(line)
            line = []
            line_width = 0.0

    push(line)
    return [_segments(item) for item in lines] or [[]]

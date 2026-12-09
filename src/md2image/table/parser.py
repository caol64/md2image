"""Markdown → Table。表格之外的内容一律忽略。"""

from __future__ import annotations

import warnings
from collections.abc import Iterator

from markdown_it import MarkdownIt
from markdown_it.token import Token

from md2image.table.model import Alignment, Cell, Table, TextRun

_STYLE_TO_ALIGNMENT = {
    "text-align:left": Alignment.LEFT,
    "text-align:center": Alignment.CENTER,
    "text-align:right": Alignment.RIGHT,
}

_MERGE_SEPARATOR = " / "


class EmptyDocumentError(ValueError):
    """输入为空或只有空白。"""


class NoTableFoundError(ValueError):
    """输入里没有 Markdown 表格。"""


class InvalidTableError(ValueError):
    """表格结构不合法（无表头、缺分隔行、没有数据行等）。"""


def _markdown() -> MarkdownIt:
    # linkify 需要额外依赖，第一阶段不渲染链接，关掉即可。
    return MarkdownIt("gfm-like", {"linkify": False})


def _runs_from_inline(token: Token) -> list[TextRun]:
    runs: list[TextRun] = []
    bold = 0
    italic = 0
    for child in token.children or []:
        if child.type == "strong_open":
            bold += 1
        elif child.type == "strong_close":
            bold -= 1
        elif child.type == "em_open":
            italic += 1
        elif child.type == "em_close":
            italic -= 1
        elif child.type == "text":
            runs.append(TextRun(child.content, bold=bold > 0, italic=italic > 0))
        elif child.type == "code_inline":
            runs.append(TextRun(child.content, code=True))
        elif child.type == "softbreak" or child.type == "hardbreak":
            runs.append(TextRun(" "))
        elif child.type in {"html_inline", "image"}:
            # 第一阶段不支持行内 HTML 与图片，保留其可见文字而不是直接丢弃
            text = child.content or (child.children[0].content if child.children else "")
            if text:
                runs.append(TextRun(text, bold=bold > 0, italic=italic > 0))
        elif child.nesting == 0 and child.content:
            runs.append(TextRun(child.content, bold=bold > 0, italic=italic > 0))
    return _merge_adjacent(runs)


def _merge_adjacent(runs: list[TextRun]) -> list[TextRun]:
    merged: list[TextRun] = []
    for run in runs:
        if merged and (merged[-1].bold, merged[-1].italic, merged[-1].code) == (run.bold, run.italic, run.code):
            previous = merged[-1]
            merged[-1] = TextRun(previous.text + run.text, run.bold, run.italic, run.code)
        else:
            merged.append(run)
    return merged


def _alignment_of(token: Token | None) -> Alignment:
    if token is None:
        return Alignment.LEFT
    style = (token.attrs or {}).get("style", "")
    return _STYLE_TO_ALIGNMENT.get(str(style), Alignment.LEFT)


def _iter_table_tokens(tokens: list[Token]) -> Iterator[list[Token]]:
    current: list[Token] | None = None
    depth = 0
    for token in tokens:
        if token.type == "table_open":
            current = [token]
            depth = 1
        elif current is not None:
            current.append(token)
            if token.type == "table_open":
                depth += 1
            elif token.type == "table_close":
                depth -= 1
                if depth == 0:
                    yield current
                    current = None


def _read_table(tokens: list[Token]) -> tuple[list[Cell], list[list[Cell]], list[Alignment]]:
    headers: list[Cell] = []
    rows: list[list[Cell]] = []
    alignments: list[Alignment] = []

    section = ""
    row_cells: list[Cell] | None = None
    row_alignments: list[Alignment] = []
    pending_inline: Token | None = None
    pending_style: Token | None = None
    saw_thead = False
    saw_tbody = False

    for token in tokens:
        if token.type in {"thead_open", "thead_close", "tbody_open", "tbody_close"}:
            section = token.type.split("_")[0]
            saw_thead = saw_thead or section == "thead"
            saw_tbody = saw_tbody or section == "tbody"
        elif token.type == "tr_open":
            row_cells = []
            row_alignments = []
        elif token.type in {"th_open", "td_open"}:
            pending_style = token
            pending_inline = None
        elif token.type == "inline":
            pending_inline = token
        elif token.type in {"th_close", "td_close"}:
            content = _runs_from_inline(pending_inline) if pending_inline is not None else []
            assert row_cells is not None
            row_cells.append(Cell(content))
            row_alignments.append(_alignment_of(pending_style))
            pending_inline = None
            pending_style = None
        elif token.type == "tr_close":
            assert row_cells is not None
            if section == "thead":
                headers = row_cells
                alignments = row_alignments
            else:
                rows.append(row_cells)
                if not alignments:
                    alignments = row_alignments
            row_cells = None

    if not saw_thead:
        raise InvalidTableError("表格缺少表头：Markdown 表格必须有以 |---| 构成的分隔行")

    return headers, rows, alignments


def _fit_row(row: list[Cell], width: int, row_number: int) -> list[Cell]:
    """列数不一致时补齐或合并，绝不静默丢字。"""
    if len(row) == width:
        return row
    if len(row) < width:
        warnings.warn(
            f"第 {row_number} 行只有 {len(row)} 列，少于表头的 {width} 列，已用空单元格补齐",
            stacklevel=3,
        )
        return [*row, *[Cell([]) for _ in range(width - len(row))]]

    # 保留最后一列，其余整体并入它，顺序与原文一致
    keep = row[:width]
    overflow = row[width:]
    kept_last = keep[-1]
    tail_runs = [run for cell in overflow for run in cell.content]
    text = _MERGE_SEPARATOR.join(cell.text for cell in overflow if cell.text.strip())
    warnings.warn(
        f"第 {row_number} 行有 {len(row)} 列，多于表头的 {width} 列；"
        f"最后的 {len(overflow)} 个单元格已并入最后一列：{text!r}",
        stacklevel=3,
    )
    merged_content = kept_last.content
    if tail_runs:
        separator = [TextRun(_MERGE_SEPARATOR)] if merged_content else []
        merged_content = [*merged_content, *separator, *tail_runs]
    return [*keep[:-1], Cell(merged_content)]


def parse_table(markdown: str) -> Table:
    """把 Markdown 里第一个表格解析成 Table。"""
    if not markdown.strip():
        raise EmptyDocumentError("输入为空，没有可渲染的表格")

    tokens = _markdown().parse(markdown)
    tables = list(_iter_table_tokens(tokens))
    if not tables:
        raise NoTableFoundError("输入里没有找到 Markdown 表格，需要 | 表头 | ... | 加一行 |---| 分隔行")

    if len(tables) > 1:
        warnings.warn(
            f"输入包含 {len(tables)} 个表格，只渲染第一个，其余 {len(tables) - 1} 个已忽略",
            stacklevel=2,
        )

    headers, rows, alignments = _read_table(tables[0])

    if not headers:
        raise InvalidTableError("表格没有表头单元格")
    if not rows:
        warnings.warn("表格没有数据行，只渲染表头", stacklevel=2)

    width = len(headers)
    alignments = (alignments + [Alignment.LEFT] * width)[:width]
    fitted = [_fit_row(row, width, index + 1) for index, row in enumerate(rows)]

    return Table(headers=headers, rows=fitted, alignments=alignments)

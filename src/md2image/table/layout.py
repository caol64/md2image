"""布局计算：把 Table 变成确定的像素坐标。不依赖任何图像对象。"""

from __future__ import annotations

from dataclasses import dataclass, replace

from md2image.table.measure import LineSegment, TextMeasurer, styled_chars, tokenize, wrap_cell
from md2image.table.model import Alignment, Cell, Table

# 列宽分配时对内容比例的压缩指数（1 = 完全按比例，0.5 = 平方根）
WIDTH_RATIO_EXPONENT = 0.55


class LayoutError(ValueError):
    """布局参数或表格内容无法排进画布。"""


@dataclass(frozen=True, slots=True)
class CellBox:
    x: int
    y: int
    width: int
    height: int
    lines: list[list[LineSegment]]
    alignment: Alignment


@dataclass(frozen=True, slots=True)
class RowBox:
    y: int
    height: int
    cells: list[CellBox]
    is_header: bool = False


@dataclass(frozen=True, slots=True)
class TableLayout:
    x: int
    y: int
    width: int
    height: int
    column_widths: list[int]
    header: RowBox
    rows: list[RowBox]
    header_line_height: int
    body_line_height: int
    header_padding_y: int
    body_padding_y: int

    @property
    def column_edges(self) -> list[int]:
        """每条列竖线的 x 坐标（不含最左/最右的外框）。"""
        return [self.x + sum(self.column_widths[: index + 1]) for index in range(len(self.column_widths) - 1)]

    @property
    def row_edges(self) -> list[int]:
        """横线的 y 坐标：第一条是表头线，其余是行分隔线。"""
        return [self.header.y + self.header.height, *[row.y + row.height for row in self.rows]]


@dataclass(frozen=True, slots=True)
class LayoutSettings:
    """布局尺寸参数，单位都是当前画布像素。"""

    padding_x: int
    padding_y: int
    header_padding_y: int | None = None
    # 表头线与第一行之间额外留白，参考图里这段明显比行内留白宽
    header_gap: int = 0
    # 最宽一列最多占可用宽度的多少；参考图约 0.39，说明表格普遍在折行
    widest_column_fit: float = 0.55
    column_widths: tuple[float, ...] | None = None

    @property
    def column_gap(self) -> int:
        """列之间的空当；列线上的文字各距线 padding_x，合起来就是一格完整的留白。"""
        return self.padding_x * 2

    column_padding = column_gap


def _styled(cell: Cell):
    return styled_chars(cell.content)


def _tokens_of(cell: Cell):
    return tokenize(styled_chars(cell.content))


def _natural_widths(table: Table, measurer: TextMeasurer) -> list[float]:
    """列宽依据：按"最长单元格"和"该列最宽行"取平均。

    只取最长单元格会被个别长句把列撑宽；只取表格总宽又会让短列吃亏。
    两者平均后，宽度主要由这一列里最占地方的几行决定。
    """
    widths = []
    for column in range(table.column_count):
        cells = [table.headers[column], *(row[column] for row in table.rows)]
        lengths = [measurer.line_width(_styled(cell)) for cell in cells]
        biggest = max(lengths, default=1.0)
        strongest = max(sorted(lengths)[-3:], default=1.0)
        widths.append(max(1.0, (biggest + strongest) / 2))
    return widths


def _minimum_widths(table: Table, measurer: TextMeasurer) -> list[float]:
    """硬下限：最长不可断 token 的宽度，保证硬切之外没有额外断行。"""
    widths = []
    for column in range(table.column_count):
        cells = [table.headers[column], *(row[column] for row in table.rows)]
        widths.append(
            max(
                (max((measurer.token_width(token) for token in _tokens_of(cell)), default=0.0) for cell in cells),
                default=0.0,
            )
        )
    return widths


def compute_column_widths(
    table: Table,
    measurer: TextMeasurer,
    available: int,
    settings: LayoutSettings,
) -> list[int]:
    """列宽（含内边距）。

    列宽跟着内容比例走，但一列不会超过它"不折行就能放下"的自然宽度：
    放不下的那部分宽度让给还需要空间的列，而不是硬塞给内容很短的列，
    否则短列会出现大片空白、长列反而挤着折行。
    """
    if table.column_count == 0:
        raise LayoutError("表格没有任何列")

    pad = settings.column_padding
    usable = available - pad * table.column_count
    if usable <= 0:
        raise LayoutError(
            f"画布太窄：列间至少需要 {pad}px 留白，{table.column_count} 列共需 {pad * table.column_count}px，"
            f"当前可用 {available}px"
        )

    ratios = settings.column_widths
    if ratios is not None:
        if len(ratios) != table.column_count:
            raise LayoutError(f"配置了 {len(ratios)} 个列宽比例，但表格有 {table.column_count} 列")
        if sum(ratios) <= 0:
            raise LayoutError("列宽比例之和必须大于 0")
        content = [usable * ratio / sum(ratios) for ratio in ratios]
        return _fit_content_widths(content, available, pad)

    natural = _natural_widths(table, measurer)
    minimums = _minimum_widths(table, measurer)
    shaped = [value**WIDTH_RATIO_EXPONENT for value in natural]

    if sum(natural) <= usable:
        # 内容都放得下：按内容比例放大铺满整张表
        total_shaped = sum(shaped)
        content = [usable * value / total_shaped for value in shaped]
    else:
        # 放不下：先按内容比例分配，再让每列落在 [最小宽度, 自然宽度] 内；
        # 被截掉的宽度按剩余空间转给还需要空间的列。
        content = _allocate_shrunk_widths(shaped, minimums, natural, usable)
        content = _apply_widest_column_cap(content, natural, usable, settings.widest_column_fit)

    return _fit_content_widths(content, available, pad)


def _allocate_shrunk_widths(
    weights: list[float],
    minimums: list[float],
    natural: list[float],
    available: float,
) -> list[float]:
    """把总宽按权重分给各列，同时保证每列不小于最小宽度、不超过自然宽度。"""
    count = len(weights)
    content = [0.0] * count
    active = list(range(count))
    remaining = float(available)

    while active:
        weight_sum = sum(weights[index] for index in active)
        if weight_sum <= 0:
            break
        pinned: tuple[int, float] | None = None
        for index in active:
            share = remaining * weights[index] / weight_sum
            if share <= minimums[index]:
                pinned = (index, minimums[index])
                break
            if share >= natural[index]:
                pinned = (index, natural[index])
                break
        if pinned is None:
            for index in active:
                content[index] = remaining * weights[index] / weight_sum
            break
        index, value = pinned
        content[index] = value
        remaining -= value
        active.remove(index)

    return content


def _apply_widest_column_cap(
    content: list[float],
    natural: list[float],
    usable: float,
    widest_column_fit: float,
) -> list[float]:
    """最宽列最多占可用宽度的 widest_column_fit，多出的宽度先给没到自然宽度的列。

    如果其他列已经到自然宽度、吃不下这部分宽度，剩下的仍留在最宽列，
    否则又会出现"短列被撑出大片空白"的问题。
    """
    widest_column = natural.index(max(natural))
    cap = usable * widest_column_fit
    if content[widest_column] <= cap:
        return content

    surplus = content[widest_column] - cap
    content[widest_column] = cap
    others = [index for index in range(len(content)) if index != widest_column]
    rooms = [max(0.0, natural[index] - content[index]) for index in others]
    total_room = sum(rooms)
    if total_room > 0:
        give = min(surplus, total_room)
        for index, room in zip(others, rooms, strict=True):
            content[index] += give * room / total_room
        surplus -= give
    content[widest_column] += surplus
    return content


def _fit_content_widths(content: list[float], available: int, pad: int) -> list[int]:
    widths = [max(1, round(value)) + pad for value in content]
    drift = available - sum(widths)
    if drift != 0 and widths:
        widths[-1] = max(pad + 1, widths[-1] + drift)
    return widths


def _alignment_for(table: Table, column: int) -> Alignment:
    return Alignment.LEFT if column == 0 else table.alignments[column]


def _build_row(
    cells: list[Cell],
    *,
    table: Table,
    x: int,
    y: int,
    widths: list[int],
    measurer: TextMeasurer,
    line_height: int,
    settings: LayoutSettings,
    is_header: bool,
    padding_y: int,
) -> RowBox:
    inner = [width - settings.column_padding for width in widths]
    wrapped = [wrap_cell(cell, measurer, room) for cell, room in zip(cells, inner, strict=True)]
    height = max(padding_y * 2 + max(1, len([line for line in lines if line])) * line_height for lines in wrapped)

    boxes: list[CellBox] = []
    cursor = x
    for column, (lines, width) in enumerate(zip(wrapped, widths, strict=True)):
        boxes.append(
            CellBox(
                x=cursor,
                y=y,
                width=width,
                height=height,
                lines=lines,
                alignment=_alignment_for(table, column),
            )
        )
        cursor += width
    return RowBox(y=y, height=height, cells=boxes, is_header=is_header)


def calculate_layout(
    table: Table,
    *,
    header_measurer: TextMeasurer,
    body_measurer: TextMeasurer,
    settings: LayoutSettings,
    origin_x: int,
    origin_y: int,
    max_width: int,
    header_line_height: int,
    body_line_height: int,
    ratios: tuple[float, ...] | None = None,
) -> TableLayout:
    if ratios is not None:
        settings = replace(settings, column_widths=ratios)
    widths = compute_column_widths(table, header_measurer, max_width, settings)
    header_padding_y = settings.header_padding_y if settings.header_padding_y is not None else settings.padding_y

    header = _build_row(
        table.headers,
        table=table,
        x=origin_x,
        y=origin_y,
        widths=widths,
        measurer=header_measurer,
        line_height=header_line_height,
        settings=settings,
        is_header=True,
        padding_y=header_padding_y,
    )

    rows: list[RowBox] = []
    cursor_y = origin_y + header.height + settings.header_gap
    for row in table.rows:
        box = _build_row(
            row,
            table=table,
            x=origin_x,
            y=cursor_y,
            widths=widths,
            measurer=body_measurer,
            line_height=body_line_height,
            settings=settings,
            is_header=False,
            padding_y=settings.padding_y,
        )
        rows.append(box)
        cursor_y += box.height

    return TableLayout(
        x=origin_x,
        y=origin_y,
        width=sum(widths),
        height=cursor_y - origin_y,
        column_widths=widths,
        header=header,
        rows=rows,
        header_line_height=header_line_height,
        body_line_height=body_line_height,
        header_padding_y=header_padding_y,
        body_padding_y=settings.padding_y,
    )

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
    """列宽（含内边距）。同比例表的列宽比例由最宽的一列标定。

    参考图里每列都留有足够多的空白再折行，所以这里按"内容比例"分配整张表宽，
    而不是先满足每列的自然宽度；内容再长则由折行消化，硬切只作为最后的兜底。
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
    widest = max(natural)
    widest_column = natural.index(widest)

    # 内容比例直接归一化会让"句子里带个长词"的列抢走大半宽度，
    # 开平方把差距压一档，宽度仍然跟着内容走。这个指数是拿参考图校准出来的。
    shaped = [value**WIDTH_RATIO_EXPONENT for value in natural]
    total_shaped = sum(shaped)
    content = [usable * value / total_shaped for value in shaped]

    # 最宽一列按 widest_column_fit 封顶，省下的宽度还给其他列
    cap = usable * settings.widest_column_fit
    if content[widest_column] > cap:
        surplus = content[widest_column] - cap
        content[widest_column] = cap
        others = [index for index in range(table.column_count) if index != widest_column]
        pool = sum(content[index] for index in others)
        for index in others:
            content[index] += surplus * content[index] / pool

    # 低于"最长不可断 token"的列会被硬切，先抬到最小宽度，再从有富余的列里扣
    for index, minimum in enumerate(minimums):
        if content[index] >= minimum:
            continue
        deficit = minimum - content[index]
        content[index] = minimum
        donors = [
            other for other in range(table.column_count) if other != index and content[other] - minimums[other] > 0
        ]
        donor_pool = sum(content[other] - minimums[other] for other in donors)
        if donor_pool <= 0:
            continue
        for other in donors:
            content[other] -= deficit * (content[other] - minimums[other]) / donor_pool

    return _fit_content_widths(content, available, pad)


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

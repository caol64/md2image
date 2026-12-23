import pytest

from md2image.rendering.fonts import BODY_FONT_FILENAME, CODE_FONT_FILENAME, resolve_font_path
from md2image.table.layout import LayoutError, LayoutSettings, calculate_layout, compute_column_widths
from md2image.table.measure import build_measurer
from md2image.table.model import Alignment
from md2image.table.parser import parse_table

BODY = resolve_font_path(BODY_FONT_FILENAME)
CODE = resolve_font_path(CODE_FONT_FILENAME)


def _measurer(size: int = 48):
    return build_measurer(regular=BODY, size=size, code=CODE, code_size=size - 4)


def _layout(markdown: str, *, width: int = 1240, **settings_kwargs):
    table = parse_table(markdown)
    settings = LayoutSettings(padding_x=22, padding_y=30, header_padding_y=34, **settings_kwargs)
    return table, calculate_layout(
        table,
        header_measurer=_measurer(56),
        body_measurer=_measurer(48),
        settings=settings,
        origin_x=80,
        origin_y=80,
        max_width=width,
        header_line_height=63,
        body_line_height=54,
    )


SMALL = "| A | B |\n|---|---|\n| 1 | 2 |\n"


def test_single_row_table_layout():
    _, layout = _layout(SMALL)

    assert layout.header.is_header
    assert len(layout.rows) == 1
    assert layout.width > 0
    assert layout.height == layout.header.height + layout.rows[0].height


def test_multi_column_table_columns_cover_full_width():
    _, layout = _layout(SMALL)

    assert sum(layout.column_widths) == layout.width


def test_every_cell_is_inside_the_table():
    _, layout = _layout("| A | B | C |\n|---|---|---|\n| 长文本内容需要换行 | 2 | 3 |\n")

    right = layout.x + layout.width
    for row in [layout.header, *layout.rows]:
        for cell in row.cells:
            assert layout.x <= cell.x
            assert cell.x + cell.width <= right
            assert cell.height >= 1


def test_cell_height_fits_all_lines():
    _, layout = _layout("| A |\n|---|\n| 这是很长很长的一段中文需要折行显示 |\n", width=400)

    cell = layout.rows[0].cells[0]
    visible = [line for line in cell.lines if line]
    assert len(visible) > 1
    assert cell.height >= len(visible) * layout.body_line_height


def test_wide_canvas_gives_wider_columns():
    _, narrow = _layout(SMALL, width=600)
    _, wide = _layout(SMALL, width=1200)

    assert sum(wide.column_widths) > sum(narrow.column_widths)


def test_ratio_mode_is_normalized_to_available_width():
    table = parse_table(SMALL)
    widths = compute_column_widths(
        table,
        _measurer(56),
        1240,
        LayoutSettings(padding_x=22, padding_y=30, column_widths=(1, 3)),
    )

    assert sum(widths) == 1240
    assert widths[1] > widths[0]


def test_ratio_mode_rejects_mismatched_columns():
    table = parse_table(SMALL)
    with pytest.raises(LayoutError, match="列宽比例"):
        compute_column_widths(
            table, _measurer(56), 1240, LayoutSettings(padding_x=22, padding_y=30, column_widths=(1, 2, 3))
        )


def test_too_narrow_canvas_raises():
    table = parse_table("| A | B | C |\n|---|---|---|\n| 1 | 2 | 3 |\n")
    with pytest.raises(LayoutError):
        compute_column_widths(table, _measurer(56), 60, LayoutSettings(padding_x=22, padding_y=30))


def test_first_column_is_left_aligned_and_others_follow_markdown():
    table, layout = _layout("| A | B | C |\n|:--|:--:|--:|\n| 1 | 2 | 3 |\n")

    assert table.alignments[0] == Alignment.LEFT
    assert layout.header.cells[0].alignment == Alignment.LEFT
    assert [cell.alignment for cell in layout.rows[0].cells] == list(table.alignments)


def test_header_gap_separates_header_from_first_row():
    _, without_gap = _layout(SMALL)
    _, with_gap = _layout(SMALL, header_gap=12)

    assert with_gap.rows[0].y - without_gap.rows[0].y == 12


def test_layout_is_deterministic():
    first = _layout(SMALL)[1]
    second = _layout(SMALL)[1]

    assert first.column_widths == second.column_widths
    assert [row.y for row in first.rows] == [row.y for row in second.rows]


def test_long_unbreakable_word_gets_minimum_column_width():
    table = parse_table("| A | B |\n|---|---|\n| short | supercalifragilisticexpialidocious |\n")
    widths = compute_column_widths(table, _measurer(56), 1240, LayoutSettings(padding_x=22, padding_y=30))

    assert widths[1] > widths[0]


def test_short_column_is_not_padded_with_surplus_from_long_column():
    """长内容集中在右列时，拿满宽度的是右列，左列只保留自己需要的宽度。"""
    source = (
        "| 项目 | 要求 |\n"
        "| --- | --- |\n"
        "| 硬件 | Apple Silicon Mac（M1 到 M5 都行），Intel Mac 跑不了 |\n"
        "| 系统 | 较新的 macOS（需要 Metal 4 运行时；M1–M4 芯片会自动走 Metal 3.2 的计算路径） |\n"
    )
    _, layout = _layout(source)

    assert layout.column_widths[0] < 300
    assert layout.column_widths[1] > 900
    # 左列内容不需要折行
    for row in layout.rows:
        assert len([line for line in row.cells[0].lines if line]) == 1

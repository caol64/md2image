import pytest

from md2image.table.model import Alignment, Cell, TextRun
from md2image.table.parser import (
    EmptyDocumentError,
    NoTableFoundError,
    _fit_row,
    parse_table,
)


def test_standard_table():
    table = parse_table("| A | B |\n|---|---|\n| 1 | 2 |\n")

    assert [cell.text for cell in table.headers] == ["A", "B"]
    assert [[cell.text for cell in row] for row in table.rows] == [["1", "2"]]


def test_alignments_from_separator_row():
    table = parse_table("| A | B | C |\n|:---|:---:|---:|\n| 1 | 2 | 3 |\n")

    assert table.alignments == [Alignment.LEFT, Alignment.CENTER, Alignment.RIGHT]


def test_chinese_table():
    table = parse_table("| 检查项 | 默认值 |\n|---|---|\n| Ollama 上下文 | 4,096 |\n")

    assert table.headers[0].text == "检查项"
    assert table.rows[0][0].text == "Ollama 上下文"


def test_mixed_language_cell():
    table = parse_table("| A |\n|---|\n| 支持 中文 English 混排 |\n")

    assert table.rows[0][0].text == "支持 中文 English 混排"


def test_inline_styles_are_preserved():
    table = parse_table("| A |\n|---|\n| **粗体** and *斜体* and `code` |\n")

    styled = [(run.text, run.bold, run.italic, run.code) for run in table.rows[0][0].content if run.text.strip()]
    assert styled == [
        ("粗体", True, False, False),
        (" and ", False, False, False),
        ("斜体", False, True, False),
        (" and ", False, False, False),
        ("code", False, False, True),
    ]


def test_empty_cells_are_kept():
    table = parse_table("| A | B |\n|---|---|\n|  | 2 |\n")

    assert table.rows[0][0].is_empty()
    assert table.rows[0][1].text == "2"


def test_fit_row_pads_short_rows():
    with pytest.warns(UserWarning, match="少于表头"):
        row = _fit_row([Cell([TextRun("1")])], 3, 1)

    assert len(row) == 3
    assert row[1].is_empty()
    assert row[2].is_empty()


def test_fit_row_merges_overflow_without_losing_text():
    with pytest.warns(UserWarning, match="多于表头"):
        row = _fit_row([Cell([TextRun("1")]), Cell([TextRun("2")]), Cell([TextRun("3")])], 2, 1)

    assert len(row) == 2
    assert row[1].text == "2 / 3"


def test_column_count_is_clamped_by_the_table_parser():
    # markdown-it 的 GFM 表格规则会按表头列数补齐/截断单元格，这里锁定该行为，
    # 避免以后换解析器时静默丢数据。
    table = parse_table("| A | B |\n|---|---|\n| 1 | 2 | 3 |\n")

    assert len(table.rows[0]) == 2
    assert [cell.text for cell in table.rows[0]] == ["1", "2"]


def test_very_long_text_is_kept_intact():
    long_text = "长" * 400
    table = parse_table(f"| A |\n|---|\n| {long_text} |\n")

    assert table.rows[0][0].text == long_text


def test_escaped_pipe_inside_cell():
    table = parse_table("| A | B |\n|---|---|\n| a \\| b | c |\n")

    assert table.rows[0][0].text == "a | b"


@pytest.mark.parametrize("source", ["", "   \n\n", "\n"])
def test_empty_input_raises(source):
    with pytest.raises(EmptyDocumentError):
        parse_table(source)


def test_non_table_input_raises():
    with pytest.raises(NoTableFoundError):
        parse_table("# 只有标题\n\n一段普通文字。\n")


def test_missing_separator_row_is_not_a_table():
    # 没有 |---| 分隔行的竖线块不是 Markdown 表格
    with pytest.raises(NoTableFoundError):
        parse_table("| A | B |\n| 1 | 2 |\n")


def test_table_without_body_rows_warns_but_parses():
    with pytest.warns(UserWarning, match="没有数据行"):
        table = parse_table("| A | B |\n|---|---|\n")

    assert table.rows == []
    assert table.column_count == 2


def test_multiple_tables_uses_first_with_warning():
    source = "| A |\n|---|\n| 1 |\n\n| B |\n|---|\n| 2 |\n"

    with pytest.warns(UserWarning, match="只渲染第一个"):
        table = parse_table(source)

    assert table.headers[0].text == "A"


def test_surrounding_markdown_is_ignored():
    source = "# 标题\n\n前文\n\n| A |\n|---|\n| 1 |\n\n结尾段落\n"
    table = parse_table(source)

    assert table.headers[0].text == "A"
    assert table.rows[0][0].text == "1"

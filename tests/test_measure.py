import pytest

from md2image.rendering.fonts import BODY_FONT_FILENAME, CODE_FONT_FILENAME, resolve_font_path
from md2image.table.measure import build_measurer, wrap_cell
from md2image.table.model import Cell, TextRun


@pytest.fixture(scope="module")
def measurer():
    return build_measurer(
        regular=resolve_font_path(BODY_FONT_FILENAME),
        size=48,
        code=resolve_font_path(CODE_FONT_FILENAME),
        code_size=44,
    )


def _texts(lines):
    return ["".join(segment.text for segment in line) for line in lines]


def test_empty_cell_yields_single_empty_line(measurer):
    assert wrap_cell(Cell([]), measurer, 200) == [[]]


def test_blank_cell_yields_single_empty_line(measurer):
    assert wrap_cell(Cell([TextRun("   ")]), measurer, 200) == [[]]


def test_short_text_stays_on_one_line(measurer):
    assert _texts(wrap_cell(Cell([TextRun("Check")]), measurer, 300)) == ["Check"]


def test_long_english_text_wraps_on_spaces(measurer):
    text = "Gemma 4 GGUF from before mid-July"
    lines = _texts(wrap_cell(Cell([TextRun(text)]), measurer, 300))

    assert len(lines) > 1
    # 带连字符的词允许在连字符后断开，其余单词必须完整
    for word in ("Gemma", "GGUF", "from", "before"):
        assert any(word in line for line in lines), f"单词 {word!r} 被从中间断开了"
    assert "".join(lines).replace(" ", "") == text.replace(" ", "")


def test_long_english_word_is_hard_split_without_overflow(measurer):
    text = "supercalifragilisticexpialidocious"
    lines = wrap_cell(Cell([TextRun(text)]), measurer, 200)

    assert len(lines) > 1
    assert "".join(_texts(lines)) == text
    for line in lines:
        width = sum(
            measurer.width(segment.text, bold=segment.bold, italic=segment.italic, code=segment.code)
            for segment in line
        )
        assert width <= 200


def test_chinese_text_wraps_between_characters(measurer):
    lines = _texts(wrap_cell(Cell([TextRun("这是一段比较长的中文句子，需要换行处理。")]), measurer, 250))

    assert len(lines) > 1
    assert "".join(lines) == "这是一段比较长的中文句子，需要换行处理。"


def test_chinese_punctuation_never_starts_a_line(measurer):
    lines = _texts(wrap_cell(Cell([TextRun("这是，一段比较长的中文句子。")]), measurer, 250))

    for line in lines[1:]:
        assert line[0] not in "，。、；：！？）》」』"


def test_mixed_language_keeps_word_boundaries(measurer):
    text = "支持 Ollama 和 LM Studio 两种运行时"
    lines = _texts(wrap_cell(Cell([TextRun(text)]), measurer, 300))

    # 拉丁单词不许被拆开，CJK 之间可以自由断开
    for word in ("Ollama", "LM", "Studio"):
        assert any(word in line for line in lines)
    assert "".join(lines).replace(" ", "") == text.replace(" ", "")


def test_inline_styles_are_kept_per_segment(measurer):
    lines = wrap_cell(Cell([TextRun("代码 "), TextRun("x = 1", code=True), TextRun(" 混排")]), measurer, 400)

    codes = [segment.code for line in lines for segment in line]
    assert any(codes) and not all(codes)


def test_code_segments_use_monospace_face(measurer):
    body_width = measurer.width("MMMM", code=False)
    code_width = measurer.width("MMMM", code=True)

    assert code_width != body_width


def test_zero_width_is_rejected(measurer):
    with pytest.raises(ValueError):
        wrap_cell(Cell([TextRun("x")]), measurer, 0)


def test_wrapping_is_deterministic(measurer):
    cell = Cell([TextRun("Gemma 4 GGUF from before mid-July")])
    assert _texts(wrap_cell(cell, measurer, 260)) == _texts(wrap_cell(cell, measurer, 260))


# --- 中西文分别选字体 -----------------------------------------------------


@pytest.fixture(scope="module")
def mixed_measurer():
    return build_measurer(
        regular=resolve_font_path(BODY_FONT_FILENAME),
        size=48,
        code=resolve_font_path(CODE_FONT_FILENAME),
        code_size=40,
        latin=resolve_font_path(CODE_FONT_FILENAME),
        latin_size=40,
    )


def test_cjk_chars_use_body_font(mixed_measurer):
    for char in ("中", "检", "，", "。", "《", "）"):
        face = mixed_measurer.face_for_char(char)
        assert face.path.name == BODY_FONT_FILENAME, f"{char!r} 应该走中文字体"


def test_latin_chars_use_latin_font(mixed_measurer):
    for char in ("A", "z", "4", ",", "(", "—", "%", " "):
        face = mixed_measurer.face_for_char(char)
        assert face.path.name == CODE_FONT_FILENAME, f"{char!r} 应该走西文字体"


def test_code_runs_always_use_code_font(mixed_measurer):
    assert mixed_measurer.face_for_char("中", code=True).path.name == CODE_FONT_FILENAME


def test_mixed_text_width_sums_both_fonts(mixed_measurer):
    cjk_only = mixed_measurer.face_for().measure("检查")
    latin_only = mixed_measurer.face_for_char("C").measure("Check")

    assert mixed_measurer.measure_text("检查Check") == pytest.approx(cjk_only + latin_only)


def test_line_metrics_cover_both_fonts(mixed_measurer):
    ascent, descent = mixed_measurer.line_metrics()
    body_ascent = mixed_measurer.face_for().ascent()
    latin_ascent = mixed_measurer.face_for_char("A").ascent()

    assert ascent >= max(body_ascent, latin_ascent)
    assert ascent + descent >= mixed_measurer.face_for().line_height()


def test_measurer_without_latin_config_keeps_old_behaviour():
    legacy = build_measurer(
        regular=resolve_font_path(BODY_FONT_FILENAME),
        size=48,
        code=resolve_font_path(CODE_FONT_FILENAME),
        code_size=40,
    )

    assert legacy.face_for_char("A").path.name == BODY_FONT_FILENAME
    assert legacy.measure_text("Check") == pytest.approx(legacy.face_for().measure("Check"))


# --- 卡死回归：标点紧跟超长单词 -------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "实现（llama.cpp）",
        "（supercalifragilisticexpialidocious",
        "《verylongwordwithoutspaces》",
        "短 n-gram 统计",
    ],
)
@pytest.mark.parametrize("width", [40, 60, 80, 120, 180])
def test_wrapping_terminates_for_punctuation_next_to_long_word(text, width):
    """避头标点 + 超长单词最容易让折行原地打转，这里锁死必须终止。"""
    measurer = build_measurer(
        regular=resolve_font_path(BODY_FONT_FILENAME),
        size=48,
        code=resolve_font_path(CODE_FONT_FILENAME),
        code_size=40,
        latin=resolve_font_path(CODE_FONT_FILENAME),
        latin_size=40,
    )
    lines = wrap_cell(Cell([TextRun(text)]), measurer, width)

    assert "".join("".join(segment.text for segment in line) for line in lines).replace(" ", "") == text.replace(
        " ", ""
    )


def test_narrow_columns_do_not_hang_end_to_end():
    """一个会让列宽小于单词宽度的输入，必须能渲染完。"""
    from md2image import render

    markdown = (
        "| a | b | c | d | e |\n|---|---|---|---|---|\n| 实现（llama.cpp） | 统计短 n-gram 的概率 | x | y | z |\n"
    )
    image = render(markdown, width=600)

    assert image.width == 600


# 曾让折行陷入死循环的表格：5 列中文 + 英文术语，首列表头"实现（llama.cpp）"的
# 超长单词 llama.cpp 恰好比列宽宽一点点，会触发"避头标点 + 超长词"的组合。
WORST_CASE_TABLE = """| 实现（llama.cpp） | 查找方式 | 草稿来源 | 是否跨请求 | 主要代价 |
| --- | --- | --- | --- | --- |
| `ngram-simple` | 在历史里找最近一次匹配 | 匹配位置后的 m 个 Token | 否 | 最直观，长上下文下查找开销明显 |
| `ngram-map-k` | 当前上下文窗口内的 n-gram 哈希表 | 匹配后的 m-gram | 否 | 需要维护哈希表 |
| `ngram-map-k4v` | 哈希表，每个 Key 记 4 个候选 | 频次最高的 m-gram | 否 | 实验性实现 |
| `ngram-mod` | 跨 slot 共享的哈希池 | 逐 Token 取下一个 | 是 | 哈希碰撞会覆盖旧条目，模式质量取决于池子 |
| `ngram-cache` | 统计短 n-gram 的概率 | 按统计概率生成 | 文档未说明 | 更像统计模型，效果依赖统计质量 |
"""


def test_long_table_input_renders_without_hanging():
    """窄列 + 超长单词 + 避头标点的组合曾让折行死循环，这里锁死端到端能出图。"""
    from md2image import render

    image = render(WORST_CASE_TABLE)

    assert image.width == 1400
    assert image.height > 0

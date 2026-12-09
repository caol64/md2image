"""把 TableLayout 画成图片：纸 → 高亮 → 线 → 文字。"""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw

from md2image.commons.colors import parse_color
from md2image.commons.rng import derive_rng
from md2image.effects.brush import brush_highlight
from md2image.effects.handdrawn import draw_horizontal_rule, draw_vertical_rule
from md2image.effects.paper import paper_background
from md2image.table.layout import CellBox, TableLayout
from md2image.table.measure import TextMeasurer
from md2image.themes.loader import Theme


@dataclass(frozen=True, slots=True)
class RenderPlan:
    """所有画布尺寸已换算成最终像素后的一组参数。"""

    canvas_size: tuple[int, int]
    layout: TableLayout
    header_measurer: TextMeasurer
    body_measurer: TextMeasurer
    highlighted_rows: frozenset[int]
    theme: Theme
    seed: int
    scale: float
    # 透明背景：不画纸张、也不做内容紧包以外的额外留白，方便直接贴到别的版面上
    transparent: bool = False


def _draw_row_highlight(plan: RenderPlan, canvas: Image.Image) -> None:
    highlight = plan.theme.highlight
    if highlight.effect == "none" or not plan.highlighted_rows:
        return

    color = parse_color(highlight.color)
    base_alpha = highlight.opacity
    scale = plan.scale
    bleed_x = round(highlight.bleed_x * scale)
    bleed_y = round(highlight.bleed_y * scale)
    irregularity = highlight.irregularity * scale
    layout = plan.layout

    for row_index in sorted(plan.highlighted_rows):
        row = layout.rows[row_index]
        band_height = row.height + bleed_y * 2
        left = layout.x - bleed_x
        right = layout.x + layout.width + bleed_x
        width = right - left
        if width <= 0 or band_height <= 0:
            continue

        rng = derive_rng(plan.seed, f"highlight:{row_index}")
        patch = brush_highlight(
            (width, band_height),
            color=(color[0], color[1], color[2], round(base_alpha * 255)),
            irregularity=irregularity,
            rng=rng,
            band_height=band_height,
            feather=max(2, round(6 * scale)),
        )
        canvas.alpha_composite(patch, (left, row.y - bleed_y))


def _draw_grid(plan: RenderPlan, canvas: Image.Image) -> None:
    grid = plan.theme.grid
    layout = plan.layout
    color_header = parse_color(grid.header_color)
    color_row = parse_color(grid.row_color)
    color_column = parse_color(grid.column_color)
    scale = plan.scale
    irregularity = grid.irregularity * scale
    effect_drawn = grid.effect == "handdrawn"

    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    x0 = layout.x
    x1 = layout.x + layout.width
    table_top = layout.y
    table_bottom = layout.y + layout.height

    ys = layout.row_edges
    for index, y in enumerate(ys):
        is_header_rule = index == 0
        width = max(1, round((grid.header_width if is_header_rule else grid.row_width) * scale))
        color = color_header if is_header_rule else color_row
        rng = derive_rng(plan.seed, f"rule-h:{index}")
        if effect_drawn:
            # 表头线略粗、扰动略小，正文行线更轻
            draw_horizontal_rule(
                layer,
                x0=x0,
                x1=x1,
                y=y,
                width=width,
                color=color,
                irregularity=irregularity * (0.6 if is_header_rule else 1.4),
                rng=rng,
            )
        else:
            ImageDraw.Draw(layer).line([(x0, y), (x1, y)], fill=color, width=width)

    for index, x in enumerate(layout.column_edges):
        width = max(1, round(grid.column_width * scale))
        rng = derive_rng(plan.seed, f"rule-v:{index}")
        color = color_column
        if effect_drawn:
            draw_vertical_rule(
                layer,
                x=x,
                y0=table_top,
                y1=table_bottom,
                width=width,
                color=color_column,
                irregularity=irregularity,
                rng=rng,
            )
        else:
            ImageDraw.Draw(layer).line([(x, table_top), (x, table_bottom)], fill=color, width=width)

    canvas.alpha_composite(layer)


def _split_by_face(measurer, text: str, segment) -> list[tuple[str, tuple[bool, bool, bool]]]:
    """把一段文字按"会不会换字体"切成连续片段，保证每片只用一种字体绘制。"""
    pieces: list[tuple[str, tuple[bool, bool, bool]]] = []
    current = ""
    current_face = None
    flags = (segment.bold, segment.italic, segment.code)
    for char in text:
        face = measurer.face_for_char(char, bold=segment.bold, italic=segment.italic, code=segment.code)
        if current and face is not current_face:
            pieces.append((current, flags))
            current = ""
        current += char
        current_face = face
    if current:
        pieces.append((current, flags))
    return pieces


def _draw_cell_text(
    draw: ImageDraw.ImageDraw,
    box: CellBox,
    *,
    measurer: TextMeasurer,
    line_height: int,
    padding_x: int,
    padding_y: int,
    color: tuple[int, int, int, int],
) -> None:
    visible = [line for line in box.lines if line]
    if not visible:
        return

    inner_width = box.width - padding_x * 2
    block_height = len(visible) * line_height
    top = box.y + max(padding_y, (box.height - block_height) // 2)

    # 一行里中文字体与西文字体交替出现，按字符切段后各自绘制，基线统一
    primary = measurer.face_for()
    metrics_ascent, metrics_descent = measurer.line_metrics()
    for row_index, line in enumerate(visible):
        pieces: list[tuple[str, tuple[bool, bool, bool]]] = []
        for segment in line:
            pieces.extend(_split_by_face(measurer, segment.text, segment))
        widths = [
            measurer.measure_text(text, bold=bold, italic=italic, code=code) for text, (bold, italic, code) in pieces
        ]
        # 行尾空格只留约 1/5 字宽的间隙，避免左对齐的短行看起来明显偏短
        if pieces and pieces[-1][0].isspace():
            widths[-1] = primary.measure(" ") / 5
        line_width = sum(widths)
        if box.alignment == "left":
            cursor = float(box.x + padding_x)
        elif box.alignment == "right":
            cursor = float(box.x + padding_x + max(0.0, inner_width - line_width))
        else:
            cursor = float(box.x + padding_x + max(0.0, (inner_width - line_width) / 2))

        baseline = top + row_index * line_height + metrics_ascent
        baseline += max(0, line_height - metrics_ascent - metrics_descent) // 2
        for (text, (bold, italic, code)), width in zip(pieces, widths, strict=True):
            face = measurer.face_for_char(text[0], bold=bold, italic=italic, code=code)
            draw.text((cursor, baseline - face.ascent()), text, font=face.font, fill=color)
            cursor += width


def render_plan(plan: RenderPlan) -> Image.Image:
    theme = plan.theme
    if plan.transparent:
        # 透明底：不铺纸张，只留一层全透明的画布，高亮与文字照常叠上去
        canvas = Image.new("RGBA", plan.canvas_size, (0, 0, 0, 0))
    else:
        canvas = paper_background(
            plan.canvas_size,
            color=theme.background.color,
            noise=theme.background.noise * plan.scale,
            seed=plan.seed,
            texture=theme.background.texture,
        )

    _draw_row_highlight(plan, canvas)
    _draw_grid(plan, canvas)

    text_layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(text_layer)
    color = parse_color(theme.text_color)
    padding_x = round(theme.spacing.cell_padding_x * plan.scale)

    layout = plan.layout
    header_padding_y = round(theme.spacing.header_padding_y * plan.scale)
    for cell in layout.header.cells:
        _draw_cell_text(
            draw,
            cell,
            measurer=plan.header_measurer,
            line_height=layout.header_line_height,
            padding_x=padding_x,
            padding_y=header_padding_y,
            color=color,
        )

    for row in layout.rows:
        for cell in row.cells:
            _draw_cell_text(
                draw,
                cell,
                measurer=plan.body_measurer,
                line_height=layout.body_line_height,
                padding_x=padding_x,
                padding_y=round(theme.spacing.cell_padding_y * plan.scale),
                color=color,
            )

    canvas.alpha_composite(text_layer)
    return canvas

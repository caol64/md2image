# 主题参考

主题是 YAML 文件，放在 `src/md2image/themes/<name>/theme.yaml`。新增普通主题只需要新建目录、写 `theme.yaml`，不用改代码；没写的字段回落到内置默认值。

使用方式：

```bash
md2image input.md --theme path/to/theme-directory
```

```python
from md2image import load_theme, render

theme = load_theme("path/to/theme-directory")
image = render(markdown_text, theme=theme)
```

配置优先级：命令行参数 > `--config` 覆盖文件 > 主题 YAML > 系统默认值。未知 `effect`、未知配置键、非法颜色都会直接抛错，不会静默降级。

## 完整字段

```yaml
name: notebook
description: 暖白纸张 + 手写字体 + 手绘分隔线的笔记风表格

canvas:
  background: "#F5F0E4"
  width: 1400
  height: auto            # auto 或固定像素
  padding:
    top: 80
    right: 80
    bottom: 80
    left: 80

typography:
  heading:
    font: ZCOOLKuaiLe-Regular.ttf
    size: 56
  body:
    font: ZCOOLKuaiLe-Regular.ttf
    size: 48
  code:
    font: JetBrainsMono-Regular.ttf
    size: 44
  latin:                  # 西文（拉丁字母、数字、半角符号）；省略则中英统一用 body
    font: JetBrainsMono-Bold.ttf
    size: 40
  color: "#1A1A16"
  line_spacing: 1.12

spacing:
  cell_padding_x: 22
  cell_padding_y: 30
  header_padding_y: 34
  header_gap: 12
  widest_column_fit: 0.42 # 最宽一列最多占可用宽度的比例
  column_widths: null     # 例：[36, 32, 32] 按比例固定列宽；null 为自动

table:
  grid:
    effect: handdrawn     # handdrawn | straight
    header_color: "#2A2A26"
    header_width: 3.2
    row_color: "#8C8C84"
    row_width: 2.5
    column_color: "#2A2A26"
    column_width: 2.2
    irregularity: 1.5
  highlight:
    effect: brush         # brush | none
    color: "#B1BAAD"
    opacity: 0.9
    irregularity: 3.5
    bleed_x: 22
    bleed_y: 8

background:
  effect: paper           # paper
  noise: 2.0
  texture: null           # 可选纹理图片路径

render:
  scale: 1.0
  seed: 42
```

## 字段说明

| 字段 | 说明 |
| --- | --- |
| `canvas.background` | 纸张底色（`--transparent` 时忽略） |
| `canvas.width` / `canvas.height` | 画布宽高；`height: auto` 按内容自适应 |
| `canvas.padding.*` | 画布四周留白 |
| `typography.heading` / `body` | 表头与正文的中文字体、字号 |
| `typography.code` | 行内代码字体、字号（应使用等宽字体） |
| `typography.latin` | 西文字体、字号；`font: null` 可关闭分派 |
| `typography.color` | 文字颜色 |
| `typography.line_spacing` | 行距倍率 |
| `spacing.cell_padding_x` | 单元格左右内边距 |
| `spacing.cell_padding_y` / `header_padding_y` | 正文、表头上下内边距 |
| `spacing.header_gap` | 表头线与首行之间的额外间距 |
| `spacing.widest_column_fit` | 最宽列占可用宽度的上限 |
| `spacing.column_widths` | 固定列宽比例；`null` 为自动列宽 |
| `table.grid.effect` | 分隔线效果：`handdrawn` 手绘、`straight` 直线 |
| `table.grid.*` | 表头线、行线、列线的颜色/线宽，以及手绘扰动程度 |
| `table.highlight.effect` | 高亮效果：`brush` 笔刷、`none` 不画 |
| `table.highlight.*` | 高亮颜色、不透明度、扰动与溢出范围 |
| `background.effect` / `noise` / `texture` | 纸张背景效果、噪声强度、可选纹理 |
| `render.scale` / `render.seed` | 默认输出倍数与随机种子 |

## 添加主题的最小示例

```yaml
name: brand
canvas:
  background: "#FFFFFF"
  width: 1000
typography:
  body:
    size: 46
table:
  grid:
    effect: straight
  highlight:
    effect: none
background:
  noise: 0
```

字体名可以写 `fonts/` 目录下的文件名、相对当前目录的路径或绝对路径。缺字会渲染成方块并给出告警。

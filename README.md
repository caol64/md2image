<div align="center">
    <img alt = "logo" src="docs/images/logo-full.svg" width="128" />
</div>

# markdown-to-image

[![PyPI](https://img.shields.io/pypi/v/markdown-to-image.svg)](https://pypi.org/project/markdown-to-image/)
[![Python](https://img.shields.io/pypi/pyversions/markdown-to-image.svg)](https://pypi.org/project/markdown-to-image/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/caol64/md2image/blob/main/LICENSE)

[墨绘](https://yuzhi.tech/md2image)，把 Markdown 表格直接变成适合公众号文章和小红书卡片的配图。

`md2image` 会按表格内容自动排版并生成 PNG 或 WebP，提供手绘笔记主题、透明背景和自定义主题。可通过命令行、Python API 或本地网页使用；渲染由 Pillow 完成，不依赖浏览器或前端运行时。

![md2image 将同一段 Markdown 表格生成公众号文章配图和小红书卡片](https://raw.githubusercontent.com/caol64/md2image/main/docs/images/hero.webp)

- 暖白纸张、手写字体、手绘分隔线与笔刷高亮
- 中文与全角标点用手写体，西文与数字用等宽粗体；中英混排自动换行
- 列宽、行高、画布按内容自适应，支持 PNG / WebP
- 主题用 YAML 定义，新增主题无需改代码
- 同输入、同主题、同 seed 逐像素一致
- 内置命令行、网页界面与 Python API

## 安装

> [!NOTE]
> 
> PyPI 包名是 `markdown-to-image`，命令行命令和 Python 导入名都是 `md2image`。

```bash
pip install markdown-to-image
```

需要 Python 3.11 或更高版本。内置字体随包分发，安装后即可使用。也可以安装为独立命令行工具：

```bash
uv tool install markdown-to-image
# 或
pipx install markdown-to-image
```

从源码开发：

```bash
git clone https://github.com/caol64/md2image.git
cd md2image
uv sync
```

## 快速开始

创建一个 Markdown 文件：

```markdown
| 工具 | 用途 |
| --- | --- |
| Pillow | 图像处理 |
| markdown-it-py | Markdown 解析 |
```

保存为 `table.md` 后运行：

```bash
md2image table.md
# 输出 table.png

# 高亮第 0 行数据（不含表头），输出 2 倍图
md2image table.md -o note.png --highlight-rows 0 --scale 2

# 从标准输入读取，输出 WebP
cat table.md | md2image - -o out.webp
```

未指定输出路径时，文件与输入同目录同名，格式默认为 PNG；输出格式也可以由 `.png` 或 `.webp` 后缀推断。

## 内置主题

| notebook（默认） | minimalist | notebook-light |
| :---: | :---: | :---: |
| ![notebook 暖白纸张手绘主题](https://raw.githubusercontent.com/caol64/md2image/main/docs/images/theme-notebook.png) | ![minimalist 白底直线主题](https://raw.githubusercontent.com/caol64/md2image/main/docs/images/theme-minimalist.png) | ![notebook-light 浅色文字主题](https://raw.githubusercontent.com/caol64/md2image/main/docs/images/theme-notebook-light.png) |
| 暖白纸张、手绘线条、笔刷高亮 | 白底、直线分隔、无高亮 | notebook 版式，浅色文字；配透明输出用于深色背景 |

自定义主题只需写一个 `theme.yaml`，其余字段回落到默认值：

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
    effect: straight      # handdrawn | straight
  highlight:
    effect: none          # brush | none
background:
  noise: 0
```

用 `--theme path/to/brand` 或 `load_theme("path/to/brand")` 加载。完整字段与说明见[主题参考](docs/theme-reference.md)。未知 key、未知 effect 或非法颜色会直接报错，不会静默降级。

## 字体

内置字体按字符类别分工：中文与全角标点使用手写字体，西文和数字使用等宽字体，行内代码使用独立等宽字体。可分别用 `--font`、`--latin-font`、`--code-font` 覆盖；更换代码字体不会连带更换正文西文字体。字体文件与授权说明见 [fonts/README.md](fonts/README.md)。

## 透明背景（社交卡片）

```bash
# 浅色卡片：默认深色文字
md2image table.md -o table.png --transparent

# 深色卡片：改用浅色文字
md2image table.md -o table.png --transparent --theme notebook-light
```

`--transparent` 去掉纸张背景并输出透明 PNG；未指定 `--width` 时会收窄四周留白。深色背景建议搭配浅色文字的 `notebook-light`；默认 `notebook` 适用于浅色背景。

## 网页界面

命令行适合批量处理；只想临时转换或先预览效果时，可以直接在浏览器粘贴表格，不必另存 Markdown 文件或记住参数。界面由本机启动的服务提供，输入和渲染都在本地完成。

![md2image 网页界面：粘贴 Markdown 表格并预览生成图片](https://raw.githubusercontent.com/caol64/md2image/main/docs/images/1.jpg)

```bash
md2image --serve            # http://127.0.0.1:8765
md2image --serve --open     # 同时打开浏览器
# 自定义端口
md2image --serve --port 9000
```

页面只有一个文本框和一个按钮：粘贴 Markdown 表格，点击生成即可预览并下载 PNG。默认只监听本机地址 `127.0.0.1`；渲染参数通过命令行指定，例如 `md2image --serve --theme minimalist --highlight-rows 0,3`。如需局域网访问，可用 `--host` 指定监听地址；请只在可信网络中开放服务。

## 常用参数

| 参数 | 说明 |
| --- | --- |
| `input` | Markdown 文件路径；`-` 表示从标准输入读取 |
| `-o, --output` | 输出路径，默认与输入同名，后缀决定格式 |
| `--theme` | `notebook`（默认）、`minimalist`、`notebook-light` 或主题目录 |
| `--highlight-rows` | 高亮数据行索引，从 0 开始，逗号分隔 |
| `--width` / `--height` | 画布尺寸（主题设计单位）；高度不填则自适应 |
| `--scale` | 输出分辨率倍数，如 `2` |
| `--transparent` | 输出透明背景 PNG |
| `--seed` | 手绘线条与笔刷的随机种子 |
| `--config` | 用户覆盖配置 YAML，优先级高于主题 |
| `--font` / `--latin-font` / `--code-font` | 分别覆盖中文 / 西文 / 行内代码字体 |
| `--format` | `png` 或 `webp` |
| `--list-themes` | 列出可用主题 |
| `--serve` | 启动网页界面 |
| `--host` / `--port` | 网页服务监听地址与端口（默认 `127.0.0.1:8765`） |
| `--open` | 启动网页界面后自动打开浏览器 |
| `--debug` | 出错时打印完整堆栈 |

完整参数与选项说明见 `md2image --help`。退出码：`0` 成功、`1` 输入或渲染错误、`2` 参数错误。

## Python API

```python
from md2image import render, render_to_file

image = render("| A | B |\n|---|---|\n| 1 | 2 |\n", theme="notebook", highlight_rows=[0])
image.save("out.png")

markdown_text = "| A | B |\n|---|---|\n| 1 | 2 |\n"
render_to_file(
    markdown_text,
    output="out.webp",
    theme="notebook-light",
    transparent=True,
    scale=2,
    seed=7,
)
```

`render(...)` 返回 Pillow 的 `Image.Image`，不写入文件；`render_to_file(...)` 写出图片并返回 `pathlib.Path`。也可从 `md2image` 导入 `available_themes()` 列出主题，或用 `load_theme(name, overrides=...)` 加载主题配置。

## 支持范围

- 支持标准 Markdown 表格及单元格内的行内格式：普通文字、**粗体**、*斜体*、`行内代码`。当前随包字体均为单一字重，粗体与斜体只解析、不改变字形；真正生效的是行内代码样式。
- 列数不一致时补齐空单元格；多余单元格并入最后一列，并给出告警。
- 多表格输入只渲染第一个，并告警。
- 不支持：合并单元格、多行表头、单元格内图片/HTML、分页、表格以外的 Markdown 内容。

## 贡献与反馈

欢迎提交问题报告、功能建议和代码贡献。提交代码前，请运行相关测试与检查；涉及渲染外观的改动也请一并审阅视觉回归结果。

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

如有意修改视觉效果，使用以下命令更新基准图，并与代码改动一并审阅：

```bash
UPDATE_BASELINES=1 uv run pytest tests/test_visual_regression.py
```

问题报告与功能建议请提交到 [GitHub Issues](https://github.com/caol64/md2image/issues)。

## 赞助

如果你觉得本项目对你有帮助，可以给我家猫咪买点罐头 ❤️

[https://yuzhi.tech/sponsor](https://yuzhi.tech/sponsor)

## 许可

代码采用 [MIT 许可证](LICENSE)。随项目分发的字体采用 SIL Open Font License 1.1，版权归各自作者所有；字体及授权说明见 [fonts/README.md](fonts/README.md)。

# markdown-to-image

把 Markdown 表格渲染成手绘笔记风格图片的纯 Python 工具。无浏览器、无 HTML/CSS，只依赖 Pillow、markdown-it-py 和 PyYAML。

安装后命令叫 `md2image`，Python 包叫 `md2image`，PyPI 包名叫 `markdown-to-image`。

[![PyPI](https://img.shields.io/pypi/v/markdown-to-image.svg)](https://pypi.org/project/markdown-to-image/)
[![Python](https://img.shields.io/pypi/pyversions/markdown-to-image.svg)](https://pypi.org/project/markdown-to-image/)

- 暖白纸张背景 + 手写字体 + 手绘分隔线 + 笔刷高亮
- **中西文分别选字体**：中文与全角标点用手写体，拉丁字母/数字/半角符号用等宽粗体
- 中英文混排、自动换行、中文避头尾
- 列宽、行高、画布尺寸按内容自适应
- 主题用 YAML 定义，新增普通主题不用改代码
- 同样的输入 + 主题 + seed，输出逐像素一致
- 支持 PNG / WebP，命令行和 Python API 都能用

## 安装

```bash
pip install markdown-to-image
```

字体随包分发，装完就能直接出图，不需要额外下载。也可以装成本机命令：

```bash
uv tool install markdown-to-image
# 或
pipx install markdown-to-image
```

需要 Python 3.11+（Pillow 的下限）。

<details>
<summary>从源码开发</summary>

```bash
git clone https://github.com/caol64/md2image.git
cd md2image
uv sync
```

字体随仓库提交，不需要额外下载。

</details>

## 命令行

```bash
# 最基本的用法：生成同名的 input.png
md2image input.md

# 高亮数据行（从 0 开始，不含表头）、换主题、2 倍图
md2image input.md -o note.png --theme notebook --highlight-rows 0,3 --scale 2

# 从标准输入读
cat input.md | md2image - -o out.webp
```

| 参数 | 说明 |
| --- | --- |
| `input` | Markdown 文件路径；`-` 表示从标准输入读取 |
| `-o, --output` | 输出路径，默认与输入同名，后缀决定格式 |
| `--theme` | `notebook`（默认）、`minimalist`、`notebook-light`，或主题目录路径 |
| `--width` / `--height` | 画布尺寸；`--height` 不填则按内容自适应 |
| `--highlight-rows` | 高亮的数据行索引，从 0 开始，逗号分隔 |
| `--seed` | 手绘线条与笔刷的随机种子，布局不受影响 |
| `--scale` | 输出分辨率倍数，`2` 表示 2 倍图 |
| `--config` | 用户覆盖配置 YAML，优先级高于主题 |
| `--format` | `png` 或 `webp` |
| `--font` / `--latin-font` / `--code-font` | 分别换中文字体 / 西文字体 / 行内代码字体 |
| `--transparent` | 输出透明背景 PNG，四周只留少量留白，方便贴到社交卡片上 |
| `--list-themes` | 列出可用主题 |
| `--serve` | 启动网页界面（见下节） |
| `--host` / `--port` | 网页服务监听地址与端口，默认 `127.0.0.1:8765` |
| `--open` | 启动网页界面后自动打开浏览器 |
| `--debug` | 出错时打印完整堆栈 |

退出码：`0` 成功、`1` 输入或渲染错误、`2` 参数错误。默认只打印一行可读的错误，不打堆栈。

## 透明背景（贴到社交卡片）

```bash
# 浅色卡片用深色文字
md2image input.md -o table.png --transparent

# 深色卡片用浅色文字，否则字和线条会融进背景里
md2image input.md -o table.png --transparent --theme notebook-light
```

`--transparent` 会做两件事：不画纸张背景（输出真透明 PNG），并把四周 80px 的大留白收窄到 12px，
免得贴上去时多出一圈空白。显式给了 `--width` 时保留你指定的宽度，只压缩上下留白。

> **注意**：`notebook` 的文字与线条是深色，贴到深色背景上几乎看不见。
> 深色卡片请配 `notebook-light`（浅色文字与线条），或自己用 `--config` 调 `typography.color`。

## 网页界面

不想写文件就能看图时，用内置的网页界面（只用标准库 `http.server`，不需要额外依赖）：

```bash
md2image --serve            # 打开 http://127.0.0.1:8765
md2image --serve --open     # 顺便自动打开浏览器
```

页面只有一个输入框和一个按钮：粘贴 Markdown 表格，点「生成图片」，下方直接显示结果，可另存为 PNG。
`Ctrl+C` 停止服务。

- **默认只监听 `127.0.0.1`**，别的机器访问不到。需要局域网访问时加 `--host 0.0.0.0`，启动日志会提醒已暴露。
- 端口被占用会直接报错并提示换端口：`--port 9000`。
- 渲染参数跟着命令行走，网页里不做控件：`--serve --theme minimalist --highlight-rows 0,3`。
- 输入上限 1 MB；渲染不在磁盘留任何文件。

## Python API

```python
# pip install markdown-to-image 之后
from md2image import render, render_to_file

image = render("| A | B |\n|---|---|\n| 1 | 2 |\n", theme="notebook", highlight_rows=[0])
image.save("out.png")

render_to_file(
    markdown_text,
    output="out.webp",
    theme="minimalist",
    scale=2,
    seed=7,
    highlight_rows=[0, 2],
    overrides={"canvas": {"width": 1200}},
)
```

- `render(...) -> PIL.Image.Image`：只返回图片，不落盘。
- `render_to_file(...) -> pathlib.Path`：写出文件并返回最终路径。
- `available_themes()` / `load_theme(name, overrides=...)`：查看与复用主题对象。

## 主题

内置两个主题，都在 `src/md2image/themes/<name>/theme.yaml`：

| 主题 | 风格 |
| --- | --- |
| `notebook` | 暖白纸张、手写字体、手绘横线、灰绿笔刷高亮 |
| `minimalist` | 白底、直线分隔、默认不画高亮 |
| `notebook-light` | 版式同 `notebook`，但文字与线条是浅色，配 `--transparent` 贴深色卡片 |

新增一个普通主题：建一个目录放 `theme.yaml`，写想改的键，其余键会回落到系统默认值。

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
    effect: straight   # handdrawn | straight
  highlight:
    effect: none       # brush | none
background:
  noise: 0
```

然后用 `--theme path/to/brand` 或 `load_theme("path/to/brand")` 使用。

配置优先级：命令行参数 > `--config` 覆盖文件 > 主题 YAML > 系统默认值。
未知的 effect 名、未知的配置键、非法颜色都会直接报错，不会静默降级。

常用字段：

```text
canvas.background / width / height / padding.{top,right,bottom,left}
typography.{heading,body}.{font,size}                  # 中文（表头 / 正文）
typography.code.{font,size}                            # 行内代码
typography.latin.{font,size}                           # 西文；省略则中英统一用 body
typography.color / line_spacing
spacing.cell_padding_x / cell_padding_y / header_padding_y / header_gap
spacing.widest_column_fit / column_widths              # 列宽：自动或按比例
table.grid.{effect, header_color, header_width, row_color, row_width,
            column_color, column_width, irregularity}
table.highlight.{effect, color, opacity, irregularity, bleed_x, bleed_y}
background.{effect, noise, texture}
render.{scale, seed}
```

## 字体

| 文件 | 用于哪些字符 | 授权 |
| --- | --- | --- |
| `ZCOOLKuaiLe-Regular.ttf` | 汉字、假名、全角标点（`，。、；：！？（）《》「」`） | SIL OFL 1.1 |
| `JetBrainsMono-Bold.ttf` | 拉丁字母、数字、半角标点、`—…%` 等符号 | SIL OFL 1.1 |
| `JetBrainsMono-Regular.ttf` | 仅行内代码 `` `code` `` | SIL OFL 1.1 |

每个字符按类别单独选字体，同一行内可以中西文交替。西文用 Bold 是因为手写体笔画偏重，
Regular 的等宽字放在旁边显得发虚；行内代码仍用 Regular，靠字形差异与正文区分。

想回到"中英统一用一个字体"，把主题里的 `typography.latin` 删掉或写成 `latin: {font: null}` 即可。

字体随源码提交并打包进 wheel，`pip install` 与源码运行都不需要额外下载（详见 `fonts/README.md`）。
字体路径可以写裸文件名（`ZenMaruGothic.ttf`，从 `fonts/` 找）、相对当前目录的路径或绝对路径。

三个换字体开关互不影响，`--code-font` 不会顺手改掉正文西文。换中文字体时请确认目标字体
覆盖中文标点——缺字会渲染成方块并告警。

## 支持范围

- 表格及其单元格内的行内格式：普通文字、**粗体**、*斜体*、`行内代码`。
  注意：随项目分发的字体都只有一个字重，**粗体和斜体目前只解析、不影响字形**；
  真正生效的行内格式是 `行内代码`。
- 列数不一致时补空单元格；多余单元格并入最后一列，并给出告警，不静默丢字。
- 多表格输入只渲染第一个，并告警。

不支持：合并单元格、多行表头、表格内的图片与 HTML、分页、表格以外的 Markdown 内容。

## 开发

```bash
uv run pytest          # 测试（含视觉回归）
uv run ruff check .    # 静态检查
uv run ruff format .   # 格式化
uv run pyright         # 类型检查
```

有意修改视觉后，用下面这条命令重写视觉回归基准图，并连同基准图一起审阅：

```bash
UPDATE_BASELINES=1 uv run pytest tests/test_visual_regression.py
```

目录结构：

```text
src/md2image/
├── cli.py               # 命令行入口
├── table/               # 表格这条业务纵切：解析 → 折行 → 布局 → 绘制
├── rendering/           # 引擎编排、字体、导出
├── effects/             # 纸背景、噪声、手绘线、笔刷
├── themes/              # 主题加载与内置主题
├── assets/fonts/        # 随 wheel 分发的字体
├── webui/               # 网页界面（http.server）
└── commons/             # 颜色与确定性随机数
fonts/                   # 同一份字体的源码副本
skills/                  # Agent Skill 定义
```

## 许可

代码见 `LICENSE`。随项目下载的字体为 SIL OFL 1.1，版权归各自作者所有。
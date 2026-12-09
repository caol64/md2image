---
name: markdown-to-image
description: 把 Markdown 表格渲染成手绘笔记风格 PNG/WebP 图片时使用。用户要求"把这张表格做成图""生成表格配图""换成手绘/极简风格""高亮某几行""导出成图片"时触发。渲染由 md2image 的 Python CLI 完成，Agent 只负责选参数与校验产物。
---

# Markdown 表格转图片

## 什么时候用

- 把用户给的 Markdown / 表格数据做成图片（博客配图、笔记、卡片）。
- 给已有表格换主题、改尺寸、高亮重点行。
- 用户说"手绘风""笔记本风""极简风"的表格。

## 不要做

- 不要修改 Markdown 的原始内容（不改单元格文字、不重排行列），除非用户明确要求。
- 不要为了调样式去改 Python 源码或主题文件；只调参数。
- 不要自己用 PIL / 其他工具另画一张图。

## 步骤

1. **准备输入**：把用户内容写成临时 Markdown 文件（如 `/tmp/table.md`），只保留表格本体。
   - 表格必须是标准 Markdown 表格：`| 表头 |` + `|---|---|` 分隔行 + 数据行。
   - 不支持：合并单元格、多行表格头、表格内的图片/HTML、分页。
2. **选主题**：用户没指定就用 `notebook`。
   - `notebook`：暖白纸张 + 手写字体 + 手绘分隔线（默认，适合笔记/社媒配图）。
   - `minimalist`：白底、直线、无高亮，适合正式文档。
   - `notebook-light`：版式同 `notebook`，文字与线条为浅色；配 `--transparent` 用于深色背景。
3. **选重点行**：只有用户明确指定（"高亮第 2 行""突出 Ollama 那行"）才传 `--highlight-rows`。
   - 编号是**数据行索引，从 0 开始，不含表头**：第一行数据 = 0。
   - 不要自己"智能推荐"重点行。
4. **选尺寸**：默认 1400 宽即可。需要高清图时加 `--scale 2`。
   - 只有用户明确要固定高度才加 `--height`，否则高度自适应内容。
5. **渲染**：

```bash
md2image /tmp/table.md -o /tmp/out.png --theme notebook --highlight-rows 0
```

6. **校验产物**：确认输出文件存在且非空；失败时把 CLI 的 stderr 原样转述给用户。
   - CLI 退出码：0 成功、1 输入或渲染错误、2 参数错误。
7. **交付**：把图片路径交给用户，并说明用了哪个主题、高亮了哪些行。

## 常用参数

| 参数 | 用途 |
|---|---|
| `-o/--output` | 输出路径，后缀决定格式（`.png` / `.webp`） |
| `--theme` | `notebook`（默认）、`minimalist`、`notebook-light`，或主题目录路径 |
| `--highlight-rows` | 高亮数据行，从 0 开始，逗号分隔，如 `0,3` |
| `--width` / `--height` | 画布尺寸 |
| `--scale 2` | 2 倍图，适合高分屏 |
| `--seed` | 改变手绘线条与笔刷的随机形态，布局不变 |
| `--font` / `--latin-font` / `--code-font` | 分别换中文字体 / 西文字体 / 行内代码字体 |
| `--config` | 用户覆盖配置 YAML（优先级高于主题） |
| `--list-themes` | 列出可用主题 |
| `--transparent` | 透明背景 PNG，适合贴到社交卡片；深色卡片需配 `--theme notebook-light` |
| `--serve` | 启动网页界面，让用户自己粘贴 Markdown 预览 |

## 要做社交卡片配图时

用户说"贴到卡片上""要透明背景""放到海报里"时：

1. 加 `--transparent`（去掉纸张、收窄留白）。
2. **问清楚卡片是深色还是浅色**：
   - 浅色卡片 → 默认 `notebook` 主题即可。
   - 深色卡片 → 必须加 `--theme notebook-light`，否则深色文字会融进背景看不见。
3. 提醒用户把图贴上去后检查对比度，必要时用 `--config` 调 `typography.color`。

## 交互式预览

用户想在浏览器里自己调内容时，提示他们运行 `md2image --serve`，默认地址 <http://127.0.0.1:8765>。
**Agent 自己不要依赖这个常驻服务**：批处理仍然走 CLI，服务只留给人类交互。

## 常见失败

| 报错 | 处理 |
|---|---|
| `输入里没有找到 Markdown 表格` | 检查分隔行；必要时引导用户确认表格格式 |
| `--highlight-rows 超出了数据行范围` | 按提示的有效范围改正，别猜 |
| `画布太窄` | 提高 `--width` 或减少列数 |
| `缺少字体文件` | 字体随包分发，缺失说明安装不完整：重新 `pip install markdown-to-image`，或从仓库 `fonts/` 复制字体 |
| 命令找不到 `md2image` | 提示 `pip install markdown-to-image`，包名与命令名不同 |
| 用户嫌英文字体不好看 | 改主题的 `typography.latin.font`，不要改源码 |
| `找不到主题` | 用 `--list-themes` 里的名字 |

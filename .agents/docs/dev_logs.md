# 踩坑日志

已修正、可复用的教训。开发前按关键词搜；新坑用此模板追加：

```markdown
### 结论
- **现象/根因**：
- **做法**：
- **验证**：相关测试或命令
```

## 渲染

### 折行：单向贪心，禁止回退
- **现象**：回退式实现在“避头标点紧跟超长单词”（如 `实现（llama.cpp）`）时会原地死循环。
- **做法**：超长 token 无论行内是否已有内容都硬切并**前进**，每个 token 只消费一次；避头尾在断行时处理——行尾是左括号就带到下一行，当前是右括号则连同行尾 token 一起带到下一行。空格单独成 token，收行去掉行尾空白（行尾空白只在绘制时压缩，不改换行判断）。
- **验证**：`tests/test_measure.py` 的 `test_wrapping_terminates_*`。渲染卡住先用 `faulthandler.dump_traceback_later(10, exit=True)` 拿栈，不要猜性能。

### 字体按字符分派，行盒取最大 ascent
- 字体选择是“字符类别 × 行内样式”：`face_for_char`，中文字体（含全角标点）与西文/代码分开，按字符切段绘制；行盒取参与字体的最大 ascent，否则中文被裁；西文字号独立可配（等宽字更宽）。
- `code` 必须用等宽体，手写体不能兼作等宽；`typography.code` 与 `typography.latin` 是独立角色，CLI 分别是 `--code-font` / `--latin-font`。
- 字体路径三种写法都要支持：相对当前目录优先，再主题目录，最后包内资产。相关测试：`tests/test_fonts.py`、`tests/test_measure.py`。

### 列宽：短列不超过自然宽度
- 封顶最宽列后，多出的宽度只能给还没到自然宽度的列；其他列已满时剩余留在最宽列。否则两列表格会把短列撑出大片空白、长列挤着折行。收缩用 `_allocate_shrunk_widths` 在 `[最小宽度, 自然宽度]` 内分配。
- **验证**：`tests/test_layout.py::test_short_column_is_not_padded_with_surplus_from_long_column`。

### 透明输出要配浅色主题
- `--transparent` 只关掉纸张并收窄留白；深色文字贴深色卡不可读 → 配套 `notebook-light`。相关：`tests/test_render.py`、`src/md2image/rendering/engine.py`。

## 测试与 Pillow

- **Pillow 13**：`ImageChops.difference` 对 RGBA 图的 `getbbox()` 恒为 `None`，先 `.convert("RGB")` 或比 `tobytes()`。`getpixel()` / `getextrema()` 返回类型随模式变化，测试里避免直接下标，用 `convert("L").histogram()`、`convert("RGBA").getchannel("A").histogram()` 或统一 `_alpha_at()`。
- **视觉回归**：`UPDATE_BASELINES=1` 的写盘与 `pytest.skip` 必须放在尺寸断言之前，否则尺寸变了就进不了更新分支。

## Web UI

- 拒绝超大 POST 前先按 `Content-Length` 读掉请求体（否则客户端 Broken pipe 收不到 413）。
- `BaseHTTPRequestHandler` 只反射 `do_*`，其余默认 501；显式实现 `do_HEAD`（复用 GET 不发 body）和 `do_PUT/DELETE/PATCH` 返回 405 + `Allow`。
- 测试里启停服务器用 `contextlib.contextmanager` + `finally: shutdown/server_close/join`，不要 `next(生成器)`。

## 构建与发布

- 包内资源用 `importlib.resources.files("md2image")` 定位，不要 `parents[N]` 推算（源码树成立、site-packages 不成立）。
- 字体与主题 YAML 在 `tool.hatch.build.targets.{sdist,wheel}.force-include` 两处都显式声明；只写 wheel 时 `uv build` 会因 sdist 缺文件失败。
- 校验 zip/wheel 内容用 Python `zipfile.namelist()`，别用 `unzip -l | grep -q`（`pipefail` 下 SIGPIPE 偶发误报）。
- 字体随源码提交在两处：`fonts/` 与 `src/md2image/assets/fonts/`，改字体时两处同步。

## 环境

- 本沙箱里 `~/.cache/uv` 不可写：`uv` 命令加 `UV_CACHE_DIR=$PWD/.uvcache`（该目录已在 `.gitignore`）。CI / 本机通常不需要。

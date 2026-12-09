# 踩坑日志

已踩过并已修正的真实坑，团队共享的长期记忆。开发前按关键词搜索，开发后按下方模板追加**新的、可泛化**的坑。

只收可复用的教训。一次性事实（某次构建失败、某个临时路径）不记。

## 模板

```markdown
### <一句话结论：做 X 时必须 Y>

- **现象**：
- **根因**：
- **正确做法**：
- **验证方式**：
- **相关文件**：
```

---

## 2026-12 项目建立

### `uv` 在本沙箱里必须显式指定 `UV_CACHE_DIR`

- **现象**：`uv sync` / `uv run` 直接失败，报 `Failed to initialize cache at /Users/<user>/.cache/uv: Operation not permitted`。
- **根因**：默认缓存目录在工作区之外，被文件沙箱拒绝写入；`uv` 打不开缓存就直接退出，不会退到临时目录。
- **正确做法**：所有 `uv` 命令前加 `UV_CACHE_DIR=$PWD/.uvcache`，并把 `.uvcache/` 写进 `.gitignore`。CI / 其他机器上没有这个限制时不必加。
- **验证方式**：`UV_CACHE_DIR=$PWD/.uvcache uv sync` 退出码 0，`uv run python -c "from md2image import render"` 可导入。
- **相关文件**：`README.md`、`.gitignore`

### 字体文件不入库，首次运行必须能给出可执行的补救命令

- **现象**：`.gitignore` 忽略 `*.ttf` / `*.otf` 后，新克隆的仓库里 `fonts/` 只有 README，渲染直接抛 `OSError: cannot open resource` 这种看不出原因的底层异常。
- **根因**：字体体积大不能进 git，但缺字体属于**预期状态**而非异常状态，底层异常没有指向解决方案。
- **正确做法**：字体加载器在启动时显式检查所需文件，缺失时抛 `FontMissingError`，消息里直接写出 `uv run tools/fetch_fonts.py`。下载脚本再校验 sha256 / 字形数，防止半截文件或 404 的 HTML 被当成字体。
- **验证方式**：临时重命名字体文件后运行 CLI，应看到 `FontMissingError` 而不是 `OSError`；`tests/test_fonts.py` 覆盖该分支。
- **相关文件**：`src/md2image/rendering/fonts.py`、`tools/fetch_fonts.py`、`fonts/README.md`

### Google Fonts 的 `fonts.google.com/download` 不可用，只能走 raw 地址

- **现象**：`curl -L "https://fonts.google.com/download?family=ZCOOL%20KuaiLe"` 返回 200，但文件是 19 万字节的 HTML；`unzip` 报 `End-of-central-directory signature not found`。
- **根因**：该下载端点做浏览器重定向/JS 校验，命令行拿到的是落地页而非 zip。
- **正确做法**：从 `raw.githubusercontent.com/google/fonts/main/ofl/<family>/<File>.ttf` 直接取（已实测 200 且体积正确）。同理，`github.com/.../raw/...` 形式也可用，但 `blob` 链接会返回 HTML。
- **验证方式**：下载后 `tools/fetch_fonts.py` 的字形数校验（ZCOOL KuaiLe 期望 7055）。
- **相关文件**：`tools/fetch_fonts.py`、`fonts/README.md`

### 手写体不能同时当等宽字体用

- **现象**：ZCOOL KuaiLe 覆盖中文、ASCII 和中文标点，看起来可以一统天下；但把行内代码也交给它渲染后，代码与正文几乎无法区分。
- **根因**：手写体的字形宽度随机、笔画随意，等宽语义完全丢失；`code` 样式本来就靠"等宽 + 明显不同的字形"来传达"这是代码"。
- **正确做法**：`code` run 单独走 JetBrains Mono（真等宽），其余文字走 ZCOOL；两类字体基线不同，同一行混排时要按主字体的 ascender 显式对齐，否则代码片段会上下跳。
- **验证方式**：`tests/test_fonts.py` 断言 `code` run 命中 JetBrains Mono 且混排行的基线偏差小于 2px。
- **相关文件**：`src/md2image/rendering/fonts.py`、`src/md2image/table/measure.py`
## 2026-12 渲染实现期间

### Pillow 13 的 `ImageChops.difference` 对 RGBA 图返回 `getbbox() is None`

- **现象**：两张明显不同的 RGBA 图求差后 `diff.getbbox()` 返回 `None`，看起来"完全一样"；把其中一张转成 RGB 再求差就正常。
- **根因**：Pillow 13 的 RGBA 差值图带一个全透明的 alpha 通道，bbox 计算把透明像素当成背景忽略了。
- **正确做法**：比较前先 `.convert("RGB")`，或者直接用 `tobytes()` 比字节、用 `ImageStat.Stat(diff).extrema` 判差异，不要依赖 RGBA 差值的 bbox。
- **验证方式**：`tests/test_render.py` 里的 `_differs()` 与 `tests/test_visual_regression.py`。
- **相关文件**：`tests/test_render.py`、`tests/test_visual_regression.py`

### `Image.getextrema()` / `getpixel()` 的返回类型随模式变化，pyright 会报错

- **现象**：`image.getextrema()[0] < 80` 在 pyright 下报 `__getitem__ not defined on float`；`getpixel()` 在单通道图上返回 `float`。
- **根因**：`getextrema()` 的返回类型取决于图像模式（`tuple[float, float]` 或 `tuple[tuple[int, int], ...]`），运行时才知道。
- **正确做法**：判断"有没有深色像素"用 `image.convert("L").histogram()` 累加；判断"背景色对不对"先 `.convert("RGB")` 再用 `pytest.approx`。
- **验证方式**：`uv run pyright` 0 error。
- **相关文件**：`tests/test_render.py`

### 字体常量路径必须相对 `__file__` 推导，不能写到安装后的包目录里

- **现象**：字体放在仓库根的 `fonts/`，而包被安装到 site-packages；用 `Path("fonts")` 相对当前工作目录找字体，换个目录运行就找不到。
- **根因**：字体是"随仓库分发的资源"，不是"随包安装的模块数据"。
- **正确做法**：`PROJECT_ROOT = Path(__file__).resolve().parents[3]`，再从它拼 `fonts/`；主题 YAML 里的字体名先按"相对主题文件目录"解析，找不到再回落到 `fonts/`。
- **验证方式**：`tests/test_fonts.py` 断言 `resolve_font_path(...)` 指向存在的文件。
- **相关文件**：`src/md2image/rendering/fonts.py`、`src/md2image/table/measure.py`

### 折行把空格当普通字符排，会导致"看起来放得下却折行"和重排后丢空格

- **现象**：`LM Studio context` 明明量化后能排进一行，却因为行尾那个空格的宽度多出几像素而被断开；早期版本还在折行时把空格删掉，拼回去就变成 `Gemma4GGUF`。
- **根因**：空格与词一起累计宽度时会被计入行宽，而折行后又要靠空白来还原原文。
- **正确做法**：空白单独成 token；累计宽度时包含空格（还原文本需要），但绘制行尾空白时只用手感合适的半个字宽间隙。所有"压缩行尾空格"只改绘制坐标，绝不改测量的换行判断。
- **验证方式**：`tests/test_measure.py` 的 `test_long_english_text_wraps_on_spaces` 与渲染结果目测。
- **相关文件**：`src/md2image/table/measure.py`、`src/md2image/table/render.py`

### 混排字体必须"按字符切段绘制"，行盒要取两套字体的最大 ascent

- **现象**：一行里写 `4,096（24GB）` 或 `Ollama 上下文` 时，中文用一套字体、西文用另一套字体是需求本身；如果按"整段 run"选字体，一行就只能有一种字体，中英混排要么全部变手写体、要么全部变等宽体。
- **根因**：字体选择原来是二维中的一维（只看 bold/italic/code），而"字符属于哪种文字"是第二维。
- **正确做法**：
  1. 选字体改成 `face_for_char(char, bold, italic, code)`；测量用逐字符累加，绘制前先把文本切成"连续同类字符"的片段，每片段用自己的字体画。
  2. 行盒高度取所有参与字体的 ascent/descent 最大值，基线统一放在 `line_metrics()` 算出的位置；否则同字号下中文字形更高，会被行盒裁掉。
  3. 西文字体单独可配字号（`typography.latin.size`）：等宽字体横向比中文字体宽，跟中文字号绑死会让英文串过长、整图变高近 10%。
- **验证方式**：`tests/test_measure.py` 的 `test_cjk_chars_use_body_font` / `test_latin_chars_use_latin_font` / `test_line_metrics_cover_both_fonts`；渲染结果目测中英混排无裁切、无基线跳动。
- **相关文件**：`src/md2image/table/measure.py`、`src/md2image/table/render.py`、`src/md2image/themes/loader.py`

### 视觉回归基准的更新分支要放在尺寸断言之前

- **现象**：`UPDATE_BASELINES=1` 想重写基准图，却因为基准图尺寸已变、先触发了 `assert actual.size == expected.size`，导致更新分支根本执行不到。
- **根因**：把"尺寸一致性检查"（属于比对逻辑）写在了"是否要更新基准"的判断之前。
- **正确做法**：先判断更新模式并写盘、`pytest.skip`，再做任何断言。
- **验证方式**：`UPDATE_BASELINES=1 uv run pytest tests/test_visual_regression.py` 应该通过并改写文件。
- **相关文件**：`tests/test_visual_regression.py`

### 西文与行内代码是两件事，别用同一个字体开关

- **现象**：一开始把西文字体接到 `code` 字体上，于是 `--code-font` 会连带把正文里的英文也换掉；想让英文用 Bold、代码用 Regular 就做不到。
- **根因**：主题里没有"西文"这个角色，代码字体是唯一现成的等宽字体，就被顺手复用了。
- **正确做法**：`typography` 下拆成 `code`（行内代码）与 `latin`（西文）两个角色，各自有 font/size；CLI 也拆成 `--code-font` / `--latin-font`。默认值：西文 Bold、代码 Regular——ZCOOL 笔画偏重，Regular 的等宽字放旁边会发虚。
- **验证方式**：`tests/test_render.py::test_latin_and_code_fonts_are_independent`。
- **相关文件**：`src/md2image/themes/loader.py`、`src/md2image/rendering/engine.py`、`src/md2image/cli.py`

### 字体名按"相对当前目录"优先解析

- **现象**：`--code-font fonts/JetBrainsMono-Bold.ttf` 报"缺少字体文件 .../fonts/fonts/JetBrainsMono-Bold.ttf"。
- **根因**：解析顺序是"绝对路径 → 相对主题目录 → fonts/"，相对路径被直接怼到 `fonts/` 底下，用户写 `fonts/x.ttf` 就重复了一层。
- **正确做法**：先判断"相对当前工作目录能否命中"，命中就用；再回落到主题目录、最后 `fonts/`。三种写法（裸文件名 / `fonts/x.ttf` / 绝对路径）都能用。
- **验证方式**：`uv run md2image input.md --code-font fonts/JetBrainsMono-Regular.ttf` 正常出图。
- **相关文件**：`src/md2image/rendering/fonts.py`

### 拒绝超大请求前必须先读完请求体

- **现象**：`http.server` 收到超过上限的 POST，直接返回 413 就 `return`，客户端侧报 `urllib.error.URLError: [Errno 32] Broken pipe`，拿不到那个 413。
- **根因**：TCP 是全双工；服务端关连接时客户端还在写 body，写入撞上 RST。没读走的数据留在 socket 缓冲区里。
- **正确做法**：拒绝前把 `Content-Length` 指定长度的 body 分块读掉丢弃（`_discard_body`），再发响应。这是 HTTP/1.1 不带 `Connection: close` 时普遍需要处理的细节。
- **验证方式**：`tests/test_webui.py::test_oversized_body_is_rejected`。
- **相关文件**：`src/md2image/webui/server.py`

### `BaseHTTPRequestHandler` 只实现了 do_GET/do_POST，其余方法默认 501

- **现象**：只写 `do_GET` / `do_POST` 时，`HEAD /` 和 `PUT /` 都返回 `501 Unsupported method`，与"404 或 405"的语义不符；测试里断言 405 会挂。
- **根因**：基类按 `do_<METHOD>` 反射派发，找不到方法就走 `send_error(501)`。
- **正确做法**：需要协议礼貌性时显式实现 `do_HEAD`（复用 GET 路由但不发 body）和 `do_PUT/DELETE/PATCH` 调 405 并带 `Allow` 头。
- **验证方式**：`tests/test_webui.py::test_head_request_returns_headers_only`、`test_unknown_method_on_root_is_405`。
- **相关文件**：`src/md2image/webui/server.py`

### 测试里起停 HTTP 服务器要用 contextmanager，不要用 `next(生成器)`

- **现象**：用 `next(_serve(server))` 拿客户端时，生成器被垃圾回收，中间的 `try/finally` 可能按意外顺序执行，出现"服务还没起来就 Connection refused"。
- **根因**：生成器的生命周期和回收时机不受测试控制。
- **正确做法**：写成 `@contextlib.contextmanager` 的 `running_server(...)`，在 `with` 块里发请求，`finally` 里 `shutdown()` + `server_close()` + `join`。
- **验证方式**：`tests/test_webui.py` 全绿且不泄漏端口。
- **相关文件**：`tests/test_webui.py`

### 折行算法必须是单向的：回退式实现在"标点紧跟超长单词"时会死循环

- **现象**：`examples/test.md` 第一列表头 `实现（llama.cpp）` 渲染时卡死，CPU 100%，`faulthandler` 显示一直停在 `wrap_cell` 的 `token_width`。
- **根因**：旧实现有两个互相叠加的缺陷。
  1. 超长 token（`llama` 宽 170 > 可用 180 的行里还有前置内容）只在"行是空的"时才硬切，行里有内容就落进回退分支。
  2. 回退分支把行尾 token 挪到下一行后，`index` 指回同一个词，而 `（` 是避头标点、`l` 的前一个 token 又不能断——每轮状态完全相同。
  3. 后续的补丁（把 `index` 保持在原处、加 `backed_off` 标志）只是把循环换了个形态，还会让同一个词被硬切两遍（`llama` → `ll...am...a` + `cp p`），输出变成 `llama.cpcpp`。
- **正确做法**：改成**不回退的单向贪心**——每个 token 只消费一次：
  1. 放得下就吃进去；放不下就断行。
  2. 单个 token 比整行还宽，一律硬切（不管行里有没有内容），切完立刻推进，下一轮重新取 token。
  3. 避头尾在"断行这一刻"处理：行尾是避尾标点（左括号）就带到下一行，当前 token 是避头标点（右括号）就连同行尾 token 一起带到下一行。
  4. 收行时去掉行尾空白，避免对齐时右缘多出空隙。
  因为 `index` 严格单调递增，终止性由结构保证，不需要循环计数保险。
- **验证方式**：`tests/test_measure.py::test_wrapping_terminates_for_punctuation_next_to_long_word`（4 种文本 × 5 种列宽）、`test_long_table_input_renders_without_hanging`（直接渲染 `examples/test.md`）。
- **相关文件**：`src/md2image/table/measure.py`

### 排查"渲染卡住"先看是不是确定性死循环，别猜性能问题

- **现象**：怀疑是表格太大 / 字体太大导致渲染慢。
- **根因**：实际上是无限循环；`examples/test.md` 只有 767 字节、5 行 5 列，正常渲染 0.48 秒。
- **正确做法**：用 `faulthandler.dump_traceback_later(N, exit=True)` 包住渲染调用，几秒内就能拿到卡住时的调用栈；再逐单元格用二分或打印定位到具体 cell、具体宽度。比加日志、加计时器都快。
- **验证方式**：`uv run python -c "import faulthandler; faulthandler.dump_traceback_later(10, exit=True); ...render..."`。
- **相关文件**：`src/md2image/table/measure.py`

### `getpixel()` 的返回类型随图像模式变化，`getpixel()[3]` 过不了 pyright

- **现象**：`image.getpixel((0, 0))[3]` 在 pyright 下报 `__getitem__ method not defined on type "float"` 和 `Object of type "None" is not subscriptable`；同一个写法在单通道图和 RGBA 图上行为还不一样。
- **根因**：Pillow 的 `getpixel` 返回类型标注是 `float | tuple[...] | None`，运行期才确定。
- **正确做法**：测透明/alpha 时用 `image.convert("RGBA").getchannel("A").histogram()`（看 `histogram[0]` 有没有透明像素），或写一个统一取 alpha 的小函数并 `int()` 包一层；测亮度用 `convert("L").getextrema()` 并 `isinstance(..., int)` 收窄。不要直接下标，也不要 `sum(pixel)`。
- **验证方式**：`uv run pyright` 0 error。
- **相关文件**：`tests/test_render.py`、`tests/test_cli.py`

### 透明背景不是"关掉背景"就完事：深色配色贴到深色卡上等于看不见

- **现象**：加了 `--transparent` 后，把图贴到深色卡片的实拍效果是——文字和分隔线几乎融进背景，只有笔刷高亮块浮在那里。
- **根因**：主题的配色（`typography.color`、`grid.*_color`）是为暖白纸张设计的深色，换成透明底后它们仍然叠在"别人的背景"上。
- **正确做法**：透明输出要成对提供配色变体。`notebook`（深字）+ `notebook-light`（浅字、浅线条），文档里明确"深色卡片配 notebook-light"。透明模式下把四周 80px 大留白收窄，否则贴上去会多一圈空白。
- **验证方式**：`tests/test_render.py::test_light_theme_is_available_and_readable_on_dark_background`；实测用深色渐变卡片合成对比图目测。
- **相关文件**：`src/md2image/themes/notebook-light/theme.yaml`、`src/md2image/rendering/engine.py`

### pip 安装后字体路径算错：`parents[3]` 只在源码树里成立

- **现象**：用 `uv tool install` / `pip install` 装上后，第一次渲染报 `FontMissingError`，提示的路径是 `.../lib/python3.13/fonts/ZCOOLKuaiLe-Regular.ttf`——一个根本不存在的位置。
- **根因**：`fonts.py` 用 `Path(__file__).resolve().parents[3] / "fonts"` 找字体。源码树里是 `repo/src/md2image/rendering/fonts.py`（四级上去正好是仓库根），但装进 site-packages 后是 `site-packages/md2image/rendering/fonts.py`，四级上去到了 `lib/python3.x`。同时字体文件也没被打进 wheel（`.gitignore` 忽略了 `*.ttf`，hatch 不会自动收集）。
- **正确做法**：
  1. 把字体当包数据放进 `src/md2image/assets/fonts/`，在 `tool.hatch.build.targets.wheel.force-include` 里显式声明；
  2. 路径用 `importlib.resources.files("md2image")` 定位，不要再向上推算目录层级；
  3. 源码树里没有包内资产时，回落到仓库根 `fonts/`（开发时 `uv sync` 后不下载字体的老流程仍可用）；
  4. 下载脚本同时写两处，两份都要校验 sha256 与字形数。
- **验证方式**：`uv build` 后 `unzip -l dist/*.whl | grep ttf` 能看到三个字体；在临时目录 `pip install` 该 wheel 后 `md2image --list-themes` 与渲染命令都不报缺字体。
- **相关文件**：`src/md2image/rendering/fonts.py`、`pyproject.toml`、`tools/fetch_fonts.py`

### `unzip -l | grep -q` 在 `pipefail` 下会偶发失败

- **现象**：CI 里用 `unzip -l "$wheel" | grep -q "$entry"` 逐条校验 wheel 内容，同一份 wheel 明明包含该文件，循环里却报"MISSING"，本地加 `set -euo pipefail` 时无异常，换成 `set -uo pipefail` 就复现。
- **根因**：`grep -q` 命中后立刻退出，`unzip` 还在写后续输出时收到 SIGPIPE，退出码被 `pipefail` 当成失败；取决于两边的时序，因而是偶发的。
- **正确做法**：校验压缩包内容用 `python -c` + `zipfile.namelist()` 判断成员是否存在，不依赖管道。同理，`.tar.gz` 用 `tarfile`。
- **验证方式**：本地用 `dist/*.whl` 跑一遍校验脚本，连续多次结果稳定。
- **相关文件**：`.github/workflows/publish.yml`

### 被 `.gitignore` 忽略的包数据必须同时加进 sdist 的 force-include

- **现象**：字体加进 `tool.hatch.build.targets.wheel.force-include` 后 `uv build` 直接失败：`FileNotFoundError: Forced include not found: .../markdown_to_image-0.1.0/src/md2image/assets/fonts/...`。原因 `uv build` 先构建 sdist，再从 sdist 构建 wheel。
- **根因**：`*.ttf` 被 `.gitignore` 排除，hatch 构建 sdist 时只收 git 追踪的文件，字体不在其中；wheel 的 force-include 指向的文件在 sdist 里并不存在。
- **正确做法**：给 `tool.hatch.build.targets.sdist.force-include` 也写一份同样的映射（源与目标都用 `src/...` 路径），让 sdist 带上这些文件，wheel 这一步才能成功。
- **验证方式**：`uv build` 成功；`tar tzf dist/*.tar.gz | grep ttf` 与 `unzip -l dist/*.whl | grep ttf` 都能看到字体。
- **相关文件**：`pyproject.toml`、`.gitignore`

### 字体改为随源码提交后的连带影响

- **决策**：字体（OFL/Bitstream，可自由再分发）直接提交进 git，不再让用户/CI 下载。
  打包用副本仍在 `src/md2image/assets/fonts/`，源码副本在 `fonts/`。
- **清理清单**（改这类"资源从外部获取改为随仓库分发"的决策时要一起动的地方）：
  1. `.gitignore` 里针对该资源的忽略规则；
  2. 下载/引导脚本（`tools/fetch_fonts.py`、`tools/commit_fonts.py`）；
  3. CI 里"拉取资源"和"校验资源已提交"的步骤；
  4. 面向用户的安装说明与故障提示（README、`fonts/README.md`、SKILL、`FontMissingError` 文案、测试断言）；
  5. `AGENTS.md` 里描述"资源不入库"的约定与踩坑日志索引。
- **注意**：`pyproject.toml` 的 `force-include` 仍然需要保留——显式声明包数据比依赖后端自动收集更可靠，
  与资源是否入库无关。
- **验证方式**：`git add -A --dry-run` 能看到 `fonts/*.ttf` 与 `src/md2image/assets/fonts/*.ttf`；
  `grep -r fetch_fonts` 只剩 dev_logs 里的历史记录。
- **相关文件**：`.gitignore`、`.github/workflows/publish.yml`、`fonts/README.md`、`src/md2image/rendering/fonts.py`

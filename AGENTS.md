# AGENTS.md

## 一、铁律（先读这条）

**只能使用 `uv`，严禁使用 `pip` / `pip3` / `python -m pip`。**

这些命令会把依赖装进**全局 Python 环境**，污染机器并让本地运行结果与 `uv.lock` 脱节。任何时候都不要。

| 目的 | 正确写法 |
| --- | --- |
| 安装/同步依赖 | `uv sync` |
| 跑 CLI | `uv run md2image examples/reference.md -o /tmp/out.png` |
| 跑测试 | `uv run pytest` |
| 跑单个测试 | `uv run pytest tests/test_layout.py::test_every_cell_is_inside_the_table` |
| 只跑视觉回归 | `uv run pytest tests/test_visual_regression.py` |
| 重写视觉回归基准 | `UPDATE_BASELINES=1 uv run pytest tests/test_visual_regression.py` |
| 格式化 | `uv run ruff format .` |
| 检查 | `uv run ruff check .` |
| 类型检查 | `uv run pyright` |
| 构建 | `uv build` |

临时写脚本验证也一样：`uv run python -c "..."`，不要 `python3 -c`。
需要一次性的第三方包时用 `uv run --with <包> python -c "..."`，不要装进项目环境。

## 二、精益尖叫架构

使用技能 `lean-screaming-architecture`。本项目的落地方式：

```text
src/md2image/
├── cli.py         # 薄交付层：只解析参数、调引擎、写文件
├── table/         # 表格这条业务纵切，解析 → 折行 → 布局 → 绘制都在这里闭环
├── rendering/     # 渲染编排、字体、导出
├── effects/       # 可跨主题复用的纯函数视觉效果
├── themes/        # 主题 YAML 与加载校验
├── webui/         # 网页界面：http.server 服务 + 单文件 HTML（无前端构建）
└── commons/       # 至少被三处用到的底层工具（颜色、确定性随机数）
```

判断标准：新增能力先想它属于哪个业务纵切；只有一个实现就不要写接口或基类。
现在没有 `BaseRenderer` 之类的抽象，也不要为了"以后可能要多实现"提前加回来。

## 三、踩坑日志（长期记忆）

`.agents/docs/dev_logs.md` 记录**已踩过并已修正**的真实坑，是团队共享的长期记忆。

**开发前必做**：按关键词搜索它。当前已记录：uv 缓存目录、字体随包分发、包数据必须进 sdist、
Pillow 13 的 RGBA 差值、`getextrema` 类型、字体相对路径、混排字体按字符切段、
中西文/代码字体分离、视觉基准更新顺序。

**开发后必做**：若踩到**新的、可泛化**的坑，按文件内的模板追加一节：
现象 → 根因 → 正确做法 → 验证方式 → 相关文件。

**不要写入**：一次性事实。任务流水也不必单独记录——本文件只收可复用的教训。

## 四、编码风格

- `pyright` 0 error、`ruff check` 无新增问题；改动范围外既有的 lint 问题不顺手扩散。
- 遵循 `.editorconfig` 的换行、缩进和文件末尾规则；修改已有文件时保持其局部格式，避免无关的全文件重排。
- 注释只解释非显然的业务规则、数据格式或构建行为；不要把代码改写成注释的重复说明。
- 目录和模块名称应表达业务能力，优先按业务垂直切片组织代码；通用抽象必须有明确的复用场景。
- `ruff.toml` 的 `line-length` 是 120，依赖 lint 的既有忽略项，不要随便改。

## 五、项目约定

### 字体

- 字体随源码提交（OFL/Bitstream 许可，可自由再分发），同时存在于 `fonts/`（源码副本）与
  `src/md2image/assets/fonts/`（打包进 wheel）。改字体时**两处一起改**，并同步 `fonts/README.md` 的授权说明。
- 字体角色是三个，互不替代：`typography.{heading,body}.font`（中文）、`typography.latin.font`（西文）、
  `typography.code.font`（行内代码）。不要合并成一个开关，`--code-font` 不许连带改西文。
- 中西文按**字符**分派字体，不是按 run。改动字体选择逻辑必须走 `TextMeasurer.face_for_char()`，
  并保证行盒取两套字体的最大 ascent（见 dev_logs）。
- 仓库字体都只有单一字重，`bold` / `italic` 目前只解析、不渲染。别写依赖它们的视觉断言。

### 布局与渲染

- `table/layout.py` 产出的是纯数据，**不许 import PIL 的 Image**；绘制只在 `table/render.py` 发生。
- 所有尺寸在主题里以 1400 宽的"设计单位"声明，引擎统一乘 `scale` 取整；不要在绘制层再乘一次。
- 任何随机效果都必须从 `seed` 派生局部 `random.Random`（用 `commons/rng.derive_rng`），
  禁止使用模块级或全局随机状态，否则确定性测试会挂。
- 不引入 numpy：噪声与笔刷用 Pillow + 标准库实现。加依赖前先确认现有工具做不到。

### 主题与校验

- 主题配置优先级：命令行 > `--config` 覆盖文件 > 主题 YAML > `_DEFAULTS`。
  未知 effect、未知 key、非法颜色一律抛 `ThemeValidationError`，**不允许静默降级**。
- 新增视觉能力时，先看能否用现有 effect 组合出来；确实需要新效果才在 `effects/` 加纯函数，
  并在主题里登记名字。

### 测试

- 视觉是项目的一部分，`tests/fixtures/regression/notebook_reference.png` 是冻结的基准图。
  有意的视觉变更要重写基准，并把基准图连同代码一起审阅；意外的像素差要当作回归处理。
- Pillow 13 的 `ImageChops.difference` 对 RGBA 图 bbox 无效，比较图像用
  `tests/test_render.py` 里的 `_differs()` 或 `.convert("RGB")`。
- 新增主题或字体配置时，同时补 `tests/test_themes.py` 的校验用例。

### 网页界面

- 只用标准库 `http.server`，**不引 Flask/FastAPI、不加 `package.json`、不引 CDN**
  （内网或离线环境要能打开）。页面样式写在 `webui/page.py` 的字符串里。
- 默认绑定 `127.0.0.1`。改变默认监听地址属于安全变更，需要显式说明理由。
- 页面不做渲染参数控件：参数由 CLI 传入 `RenderOptions`。要保持"一个输入框一个按钮"的形态。
- 新接口的错误信息要能直接展示给用户（`_CLIENT_ERRORS` 里的异常透出），
  内部异常只记 stderr、对外回通用 500，不要把 traceback 发给浏览器。
- 渲染结果只在内存里编码返回（`rendering.engine.encode_image`），不落到磁盘。
- 加路由或改协议要同步 `tests/test_webui.py`（用真实 HTTP 请求测，不 mock 处理器）。

### 透明输出

- `--transparent` 只关掉纸张背景（`render_plan` 里换成全透明画布），高亮、线条、文字照常叠上去。
  新增 effect 时必须保证它画在透明画布上也正确（别在 `effects/` 里隐式铺底色）。
- 透明模式下画布不再保留主题的 padding，改用 `TRANSPARENT_MARGIN`；
  用户显式给 `--width` 时只压缩上下留白，不改宽度。
- 主题的深色配色贴不到深色背景上，所以有配套的 `notebook-light`。新增深色系主题时要考虑这一对。
- 透明相关的断言用 alpha 直方图或统一的 `_alpha_at()` 取 alpha，别直接 `getpixel()[3]`（pyright 会报错，见 dev_logs）。

### 发布

- PyPI 包名是 `markdown-to-image`，导入名与命令名都是 `md2image`。改版本号在 `pyproject.toml`。
- 字体与主题 YAML 是**包数据**，在 `tool.hatch.build.targets.{sdist,wheel}.force-include` 里显式声明。
  不显式声明时 hatch 可能漏收，wheel 里就会缺字体或主题。
- 字体同时存在于 `fonts/`（源码副本）与 `src/md2image/assets/fonts/`（打包进 wheel），两处必须一致。
- 发布流程在 `.github/workflows/publish.yml`：lint → 类型检查 → 测试 → 构建 →
  校验 wheel 含包数据 → 干净环境安装并渲染 → 打 tag 时校验版本一致 → Trusted Publishing 上传。
  任何一步失败都不会发布。
- 发布前本地至少跑一次 `uv build` 并在临时 venv 里 `pip install dist/*.whl` 验证能出图。

### 文档

- `README.md` 面向使用者：安装、CLI、Python API、主题字段、字体、支持范围。
- `skills/markdown-to-image/SKILL.md` 面向 Agent：触发条件、参数映射、失败排查。
- 改 CLI 参数、主题字段或支持范围时，这三份文档要一起改。
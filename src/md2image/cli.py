"""CLI：解析参数 → 调用引擎 → 写出文件。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from md2image.rendering.engine import RenderError, render_to_file
from md2image.rendering.fonts import FontMissingError
from md2image.table.layout import LayoutError
from md2image.table.parser import EmptyDocumentError, InvalidTableError, NoTableFoundError
from md2image.themes.loader import ThemeValidationError, available_themes

EXIT_OK = 0
EXIT_INPUT_ERROR = 1
EXIT_USAGE_ERROR = 2


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="md2image",
        description="把 Markdown 表格渲染成手绘笔记风格的图片。（PyPI 包名 markdown-to-image，命令 md2image）",
    )
    parser.add_argument("input", nargs="?", help="Markdown 文件路径，用 - 表示从标准输入读取")
    parser.add_argument("-o", "--output", help="输出文件路径，默认与输入同名 .png")
    parser.add_argument("--theme", default="notebook", help="主题名或主题目录路径（默认 notebook）")
    parser.add_argument("--width", type=int, help="画布宽度（主题坐标，默认取主题配置）")
    parser.add_argument("--height", type=int, help="固定画布高度；不填则按内容自适应")
    parser.add_argument("--highlight-rows", help="高亮的数据行索引，从 0 开始，逗号分隔，例如 0,3")
    parser.add_argument("--seed", type=int, help="随机种子，相同种子输出完全一致")
    parser.add_argument("--scale", type=float, help="输出分辨率倍数，例如 2 表示 2 倍图")
    parser.add_argument("--config", help="用户覆盖配置 YAML，优先级高于主题")
    parser.add_argument("--format", choices=("png", "webp"), help="输出格式，默认按输出文件后缀推断")
    parser.add_argument("--font", help="覆盖中文字体文件路径")
    parser.add_argument("--code-font", help="覆盖行内代码字体文件路径")
    parser.add_argument("--latin-font", help="覆盖西文字体文件路径")
    parser.add_argument(
        "--transparent",
        action="store_true",
        help="输出透明背景图片：不画纸张、四周只留少量留白，方便贴到社交卡片等版面上",
    )
    parser.add_argument("--list-themes", action="store_true", help="列出可用主题")
    parser.add_argument("--serve", action="store_true", help="启动网页界面，在浏览器里粘贴 Markdown 出图")
    parser.add_argument("--host", default="127.0.0.1", help="网页服务监听地址，默认只监听本机")
    parser.add_argument("--port", type=int, default=8765, help="网页服务端口，默认 8765")
    parser.add_argument("--open", action="store_true", help="启动网页界面后自动打开浏览器")
    parser.add_argument("--debug", action="store_true", help="出错时打印完整堆栈")
    return parser


def _parse_rows(value: str | None) -> list[int] | None:
    if value is None:
        return None
    rows: list[int] = []
    for piece in value.split(","):
        piece = piece.strip()
        if not piece:
            continue
        try:
            rows.append(int(piece))
        except ValueError as error:
            raise argparse.ArgumentTypeError(f"--highlight-rows 里的 {piece!r} 不是整数") from error
    return rows


def _read_input(source: str | None) -> tuple[str, Path | None]:
    if source is None or source == "-":
        return sys.stdin.read(), None
    path = Path(source).expanduser()
    if not path.exists():
        raise FileNotFoundError(f"找不到输入文件：{path}")
    return path.read_text(encoding="utf-8"), path


def _load_config(path: str | None) -> dict:
    if path is None:
        return {}
    import yaml

    config_path = Path(path).expanduser()
    if not config_path.exists():
        raise FileNotFoundError(f"找不到配置覆盖文件：{config_path}")
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    if not isinstance(loaded, dict):
        raise ValueError(f"配置覆盖文件 {config_path} 的顶层必须是映射")
    return loaded


def _default_output(input_path: Path | None, image_format: str | None) -> Path:
    suffix = f".{image_format}" if image_format else ".png"
    if input_path is None:
        return Path(f"output{suffix}")
    return input_path.with_suffix(suffix)


def _run_server(args: argparse.Namespace, parser: argparse.ArgumentParser) -> int:
    from md2image.webui.server import PortInUseError, RenderOptions, serve

    try:
        rows = _parse_rows(args.highlight_rows)
    except argparse.ArgumentTypeError as error:
        parser.error(str(error))

    try:
        overrides = _load_config(args.config)
        options = RenderOptions(
            theme=args.theme,
            width=args.width,
            height=args.height,
            scale=args.scale,
            seed=args.seed,
            highlight_rows=rows,
            font=args.font,
            code_font=args.code_font,
            latin_font=args.latin_font,
            transparent=args.transparent,
            overrides=overrides,
        )
        serve(host=args.host, port=args.port, options=options, open_browser=args.open)
    except (PortInUseError, FontMissingError, ThemeValidationError, FileNotFoundError, OSError, ValueError) as error:
        if args.debug:
            raise
        print(f"md2image: {error}", file=sys.stderr)
        return EXIT_INPUT_ERROR
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.list_themes:
        for name in available_themes():
            print(name)
        return EXIT_OK

    if args.serve:
        if args.input is not None:
            parser.error("--serve 不接受输入文件：参数请在命令行上给出（--theme / --highlight-rows 等）")
        return _run_server(args, parser)

    if args.input is None:
        parser.error("缺少输入参数：请给出 Markdown 文件路径，或用 - 从标准输入读取")

    try:
        rows = _parse_rows(args.highlight_rows)
    except argparse.ArgumentTypeError as error:
        parser.error(str(error))

    try:
        markdown, input_path = _read_input(args.input)
        overrides = _load_config(args.config)
        output = Path(args.output).expanduser() if args.output else _default_output(input_path, args.format)
        written = render_to_file(
            markdown,
            output=output,
            image_format=args.format,
            theme=args.theme,
            width=args.width,
            height=args.height,
            scale=args.scale,
            seed=args.seed,
            highlight_rows=rows,
            font=args.font,
            code_font=args.code_font,
            latin_font=args.latin_font,
            transparent=args.transparent,
            overrides=overrides or None,
        )
    except (
        EmptyDocumentError,
        InvalidTableError,
        NoTableFoundError,
        LayoutError,
        RenderError,
        ThemeValidationError,
        FontMissingError,
        FileNotFoundError,
        UnicodeDecodeError,
        ValueError,
    ) as error:
        if args.debug:
            raise
        print(f"md2image: {error}", file=sys.stderr)
        return EXIT_INPUT_ERROR

    print(written)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())

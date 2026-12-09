"""网页界面服务：只用标准库 http.server，默认只监听本机回环地址。"""

from __future__ import annotations

import json
import sys
import threading
import traceback
import webbrowser
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from md2image.rendering.engine import RenderError, encode_image, render
from md2image.rendering.fonts import FontMissingError
from md2image.table.layout import LayoutError
from md2image.table.parser import EmptyDocumentError, InvalidTableError, NoTableFoundError
from md2image.themes.loader import ThemeValidationError, load_theme
from md2image.webui.page import PAGE

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY_BYTES = 1024 * 1024

# 这些异常的消息本来就是写给用户看的，直接回显
_CLIENT_ERRORS = (
    EmptyDocumentError,
    InvalidTableError,
    NoTableFoundError,
    LayoutError,
    RenderError,
    ThemeValidationError,
    FontMissingError,
    UnicodeDecodeError,
)


@dataclass(frozen=True, slots=True)
class RenderOptions:
    """命令行上固定的渲染参数，网页本身不提供控件。"""

    theme: str = "notebook"
    width: int | None = None
    height: int | None = None
    scale: float | None = None
    seed: int | None = None
    highlight_rows: list[int] | None = None
    font: str | None = None
    code_font: str | None = None
    latin_font: str | None = None
    transparent: bool = False
    overrides: dict[str, Any] = field(default_factory=dict)


class PortInUseError(OSError):
    """端口已被占用。"""


class _Handler(BaseHTTPRequestHandler):
    server_version = "md2image"
    sys_version = ""

    # 由 serve() 挂上来
    render_options: RenderOptions

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - 基类签名如此
        """逐请求日志太吵，只留错误；正常请求不打。"""

    def _discard_body(self, length: int) -> None:
        """读完并丢弃请求体：直接拒绝会让客户端写 socket 时撞上 broken pipe。"""
        remaining = length
        while remaining > 0:
            chunk = self.rfile.read(min(remaining, 64 * 1024))
            if not chunk:
                break
            remaining -= len(chunk)

    def _send(
        self,
        status: HTTPStatus,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(
        self, status: HTTPStatus, payload: dict[str, Any], extra_headers: dict[str, str] | None = None
    ) -> None:
        self._send(
            status,
            json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
            extra_headers=extra_headers,
        )

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        self._route()

    def _route(self, *, head_only: bool = False) -> None:
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(HTTPStatus.OK, PAGE.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/favicon.ico":
            self._send(HTTPStatus.NO_CONTENT, b"", "image/x-icon")
        elif path == "/render":
            allow = "POST"
            self._send(
                HTTPStatus.METHOD_NOT_ALLOWED,
                json.dumps({"error": "这个地址只接受 POST"}, ensure_ascii=False).encode("utf-8"),
                "application/json; charset=utf-8",
                extra_headers={"Allow": allow},
            )
        else:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"没有这个地址：{path}"})
        del head_only

    def do_HEAD(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        self._route(head_only=True)

    def do_PUT(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        self._send_method_not_allowed()

    def do_DELETE(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        self._send_method_not_allowed()

    def do_PATCH(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        self._send_method_not_allowed()

    def _send_method_not_allowed(self) -> None:
        allow = "GET, HEAD" if self.path.split("?")[0] in ("/", "/index.html", "/favicon.ico") else "POST"
        self._send_json(
            HTTPStatus.METHOD_NOT_ALLOWED,
            {"error": f"{self.command} 不支持，请用 {allow.split(',')[0]}"},
            extra_headers={"Allow": allow},
        )

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler 约定
        if self.path.split("?")[0] != "/render":
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"没有这个地址：{self.path}"})
            return

        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            self._send_json(HTTPStatus.LENGTH_REQUIRED, {"error": "请求缺少 Content-Length"})
            return
        try:
            length = int(raw_length)
        except ValueError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Content-Length 不是合法数字"})
            return
        if length > MAX_BODY_BYTES:
            # 不读 body 直接拒绝会让客户端写 socket 时撞上 broken pipe，先把请求体读掉丢弃
            self._discard_body(length)
            self._send_json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "输入太大了，请控制在 1 MB 以内"})
            return
        if length <= 0:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "请求内容为空"})
            return

        body = self.rfile.read(length)
        try:
            markdown = body.decode("utf-8")
        except UnicodeDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "内容不是合法的 UTF-8 文本"})
            return

        options = self.render_options
        try:
            image = render(
                markdown,
                theme=options.theme,
                width=options.width,
                height=options.height,
                scale=options.scale,
                seed=options.seed,
                highlight_rows=options.highlight_rows,
                font=options.font,
                code_font=options.code_font,
                latin_font=options.latin_font,
                transparent=options.transparent,
                overrides=options.overrides or None,
            )
        except _CLIENT_ERRORS as error:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(error)})
            return
        except Exception:  # noqa: BLE001 - 兜底：内部 bug 不能把 traceback 发给浏览器
            traceback.print_exc(file=sys.stderr)
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": "服务器内部错误，详情见终端日志"})
            return

        self._send(HTTPStatus.OK, encode_image(image, "png"), "image/png")


class Md2ImageServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def build_server(host: str, port: int, options: RenderOptions) -> Md2ImageServer:
    """只负责绑定端口；端口被占用时抛 PortInUseError。"""
    _Handler.render_options = options
    try:
        return Md2ImageServer((host, port), _Handler)
    except OSError as error:
        if error.errno in (48, 98, 10048):  # macOS / Linux / Windows 的 EADDRINUSE
            raise PortInUseError(f"端口 {port} 已被占用，换一个端口试试：--port {port + 1}") from error
        raise


def serve(
    *,
    host: str = DEFAULT_HOST,
    port: int = DEFAULT_PORT,
    options: RenderOptions | None = None,
    open_browser: bool = False,
    ready: threading.Event | None = None,
) -> None:
    """阻塞式启动服务，Ctrl+C 退出。"""
    resolved = options or RenderOptions()

    # 启动即校验字体与主题，避免用户点了按钮才发现环境没配好
    load_theme(resolved.theme, overrides=resolved.overrides or None)
    render("| 启动自检 |\n|---|\n| ok |", theme=resolved.theme)

    server = build_server(host, port, resolved)
    address = f"http://{host}:{server.server_address[1]}"
    print(f"md2image web UI 已启动：{address}", flush=True)
    if host not in ("127.0.0.1", "localhost", "::1"):
        print(f"警告：正在监听 {host}，局域网内其他机器也能访问这个页面", flush=True)
    print("按 Ctrl+C 退出", flush=True)

    if open_browser:
        threading.Thread(target=webbrowser.open, args=(address,), daemon=True).start()
    if ready is not None:
        ready.set()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止", flush=True)
    finally:
        server.shutdown()
        server.server_close()

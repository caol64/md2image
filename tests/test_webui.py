import contextlib
import io
import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator

import pytest
from PIL import Image

from md2image.webui.server import (
    DEFAULT_HOST,
    MAX_BODY_BYTES,
    PortInUseError,
    RenderOptions,
    build_server,
)

TABLE = "| Check | Default |\n|---|---|\n| 1 | 2 |\n"


class Client:
    def __init__(self, base: str) -> None:
        self.base = base

    def get(self, path: str) -> tuple[int, str, bytes]:
        try:
            with urllib.request.urlopen(self.base + path) as response:
                return response.status, response.headers.get("Content-Type", ""), response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers.get("Content-Type", ""), error.read()

    def post(self, path: str, body: bytes, *, content_length: int | None = None) -> tuple[int, str, bytes]:
        request = urllib.request.Request(self.base + path, data=body, method="POST")
        request.add_header("Content-Type", "text/plain; charset=utf-8")
        if content_length is not None:
            request.add_header("Content-Length", str(content_length))
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.headers.get("Content-Type", ""), response.read()
        except urllib.error.HTTPError as error:
            return error.code, error.headers.get("Content-Type", ""), error.read()

    def head(self, path: str) -> int:
        request = urllib.request.Request(self.base + path, method="HEAD")
        try:
            with urllib.request.urlopen(request) as response:
                return response.status
        except urllib.error.HTTPError as error:
            return error.code

    def method_not_allowed(self, path: str) -> tuple[int, str]:
        request = urllib.request.Request(self.base + path, method="PUT")
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, ""
        except urllib.error.HTTPError as error:
            return error.code, error.headers.get("Allow", "")


@contextlib.contextmanager
def running_server(options: RenderOptions | None = None) -> Iterator[Client]:
    server = build_server(DEFAULT_HOST, 0, options or RenderOptions())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield Client(f"http://127.0.0.1:{server.server_address[1]}")
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture()
def client() -> Iterator[Client]:
    with running_server() as instance:
        yield instance


def test_index_page_has_textarea_and_button(client):
    status, content_type, body = client.get("/")

    assert status == 200
    assert content_type.startswith("text/html")
    html = body.decode("utf-8")
    assert "<textarea" in html
    assert "生成图片" in html
    assert "/render" in html


def test_favicon_is_quiet(client):
    status, _, _ = client.get("/favicon.ico")

    assert status == 204


def test_render_returns_png(client):
    status, content_type, body = client.post("/render", TABLE.encode("utf-8"))

    assert status == 200
    assert content_type == "image/png"
    assert body[:8] == b"\x89PNG\r\n\x1a\n"
    with Image.open(io.BytesIO(body)) as image:
        assert image.width == 1400


def test_non_table_input_returns_actionable_error(client):
    status, content_type, body = client.post("/render", b"just some text")

    assert status == 400
    assert content_type.startswith("application/json")
    assert "没有找到 Markdown 表格" in json.loads(body)["error"]


def test_empty_body_is_rejected(client):
    status, _, body = client.post("/render", b"")

    assert status == 400
    assert "error" in json.loads(body)


def test_non_utf8_body_is_rejected(client):
    status, _, body = client.post("/render", b"| \xff\xfe |\n|---|\n")

    assert status == 400
    assert "UTF-8" in json.loads(body)["error"]


def test_oversized_body_is_rejected(client):
    status, _, body = client.post("/render", b"x" * (MAX_BODY_BYTES + 10))

    assert status == 413
    assert "太大" in json.loads(body)["error"]


def test_unknown_path_is_404(client):
    status, _, body = client.get("/nope")

    assert status == 404
    assert "error" in json.loads(body)


def test_get_on_render_is_method_not_allowed(client):
    status, _, _ = client.get("/render")

    assert status == 405


def test_unknown_method_on_root_is_405():
    with running_server() as client:
        status, _ = client.method_not_allowed("/")

    assert status == 405


def test_theme_option_is_respected():
    with running_server(RenderOptions(theme="minimalist")) as client:
        status, _, body = client.post("/render", TABLE.encode("utf-8"))

    assert status == 200
    with Image.open(io.BytesIO(body)) as image:
        corner = image.convert("RGB").crop((0, 0, 8, 8))
        darkest = corner.convert("L").getextrema()[0]
    assert isinstance(darkest, int) and darkest > 240, f"minimalist 主题应该是白底，实际最暗 {darkest}"


def test_head_request_returns_headers_only(client):
    assert client.head("/") == 200


def test_port_in_use_raises_clear_error():
    first = build_server(DEFAULT_HOST, 0, RenderOptions())
    try:
        port = first.server_address[1]
        with pytest.raises(PortInUseError, match="已被占用"):
            build_server(DEFAULT_HOST, port, RenderOptions())
    finally:
        first.server_close()

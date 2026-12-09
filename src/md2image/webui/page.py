"""网页界面的 HTML。单文件、无外部依赖，离线也能用。"""

from __future__ import annotations

PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>md2image</title>
<style>
  :root { color-scheme: light; }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    padding: 24px;
    font: 14px/1.6 -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif;
    background: #f5f0e4;
    color: #1a1a16;
  }
  main { max-width: 960px; margin: 0 auto; }
  h1 { font-size: 18px; font-weight: 600; margin: 0 0 4px; }
  p.hint { margin: 0 0 16px; color: #6b6b61; font-size: 13px; }
  textarea {
    width: 100%;
    min-height: 220px;
    padding: 12px;
    font: 13px/1.6 ui-monospace, Menlo, Consolas, monospace;
    color: #1a1a16;
    background: #fffdf8;
    border: 1px solid #d8d2c2;
    border-radius: 8px;
    resize: vertical;
  }
  textarea:focus { outline: 2px solid #b1baad; outline-offset: 1px; }
  .bar { display: flex; align-items: center; gap: 12px; margin: 12px 0 20px; }
  button {
    padding: 9px 20px;
    font: inherit;
    font-weight: 600;
    color: #fff;
    background: #4f6152;
    border: 0;
    border-radius: 8px;
    cursor: pointer;
  }
  button:disabled { opacity: .55; cursor: progress; }
  button:focus-visible { outline: 2px solid #1a1a16; outline-offset: 2px; }
  .status { font-size: 13px; }
  .status.error { color: #a5352b; }
  #result img {
    display: block;
    max-width: 100%;
    height: auto;
    border-radius: 8px;
    box-shadow: 0 2px 12px rgba(0, 0, 0, .08);
  }
  #result .download { display: inline-block; margin-top: 10px; color: #365039; }
  #result:empty { display: none; }
</style>
</head>
<body>
<main>
  <h1>Markdown 表格转图片</h1>
  <p class="hint">粘贴包含 Markdown 表格的内容，点「生成图片」。</p>
  <textarea id="source" spellcheck="false" placeholder="| 表头 | 表头 |&#10;|---|---|&#10;| 内容 | 内容 |"></textarea>
  <div class="bar">
    <button id="render" type="button">生成图片</button>
    <span id="status" class="status"></span>
  </div>
  <div id="result"></div>
</main>
<script>
(function () {
  var source = document.getElementById("source");
  var button = document.getElementById("render");
  var status = document.getElementById("status");
  var result = document.getElementById("result");
  var currentUrl = null;

  function setStatus(text, isError) {
    status.textContent = text || "";
    status.className = isError ? "status error" : "status";
  }

  function clearResult() {
    if (currentUrl) { URL.revokeObjectURL(currentUrl); currentUrl = null; }
    result.replaceChildren();
  }

  function showImage(blob) {
    clearResult();
    currentUrl = URL.createObjectURL(blob);
    var img = document.createElement("img");
    img.src = currentUrl;
    img.alt = "渲染结果";
    var link = document.createElement("a");
    link.href = currentUrl;
    link.download = "md2image.png";
    link.className = "download";
    link.textContent = "下载图片";
    result.append(img, link);
  }

  button.addEventListener("click", function () {
    var text = source.value;
    if (!text.trim()) { setStatus("请先粘贴 Markdown 内容", true); return; }
    button.disabled = true;
    setStatus("生成中…", false);
    fetch("/render", {
      method: "POST",
      headers: { "Content-Type": "text/plain; charset=utf-8" },
      body: text
    }).then(function (response) {
      if (response.ok) return response.blob().then(showImage);
      return response.json().then(
        function (data) { setStatus(data.error || "渲染失败", true); },
        function () { setStatus("渲染失败（" + response.status + "）", true); }
      );
    }).catch(function () {
      setStatus("请求失败，服务可能已经停止", true);
    }).finally(function () {
      button.disabled = false;
      if (result.firstChild) setStatus("已生成", false);
    });
  });

  document.addEventListener("keydown", function (event) {
    if ((event.metaKey || event.ctrlKey) && event.key === "Enter") button.click();
  });
})();
</script>
</body>
</html>
"""

__all__ = ["PAGE"]

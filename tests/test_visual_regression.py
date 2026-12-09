"""视觉回归：把排版结果和冻结的基准图逐像素比对，防止手滑改坏版面。

有意修改视觉时用 `UPDATE_BASELINES=1 uv run pytest tests/test_visual_regression.py` 重写基准，
并在提交里一并审阅基准图。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageStat

from md2image import render

ROOT = Path(__file__).resolve().parent.parent
BASELINE = Path(__file__).resolve().parent / "fixtures" / "regression" / "notebook_reference.png"
EXAMPLE = ROOT / "examples" / "reference.md"

# 允许的差异上限：抗锯齿与噪声带来的微小抖动可以接受，布局偏移或文字溢出不接受
MEAN_TOLERANCE = 1.0
SHARE_TOLERANCE = 0.01
PIXEL_TOLERANCE = 16


def _render_reference() -> Image.Image:
    return render(EXAMPLE.read_text(encoding="utf-8"), highlight_rows=[0]).convert("RGB")


def _mismatch_share(actual: Image.Image, expected: Image.Image) -> tuple[float, float]:
    diff = ImageChops.difference(actual, expected).convert("L")
    mean = ImageStat.Stat(diff).mean[0]
    histogram = diff.histogram()
    total = actual.width * actual.height
    worse_than_tolerance = sum(histogram[PIXEL_TOLERANCE + 1 :])
    return mean, worse_than_tolerance / total


@pytest.mark.skipif(not BASELINE.exists(), reason="基准图尚未生成")
def test_notebook_reference_matches_baseline(tmp_path):
    actual = _render_reference()
    with Image.open(BASELINE) as handle:
        expected = handle.convert("RGB")

    if os.environ.get("UPDATE_BASELINES") == "1":
        actual.save(BASELINE)
        pytest.skip("基准图已更新")

    assert actual.size == expected.size, "画布尺寸变了，属于需要人工确认的视觉变更"

    mean, share = _mismatch_share(actual, expected)

    actual_path = tmp_path / "actual.png"
    actual.save(actual_path)
    assert mean <= MEAN_TOLERANCE, f"平均像素差 {mean:.3f} 超出 {MEAN_TOLERANCE}；实际图见 {actual_path}"
    assert share <= SHARE_TOLERANCE, f"{share:.4%} 的像素差超过 {PIXEL_TOLERANCE}；实际图见 {actual_path}"


def test_render_is_byte_identical_across_runs():
    first = _render_reference()
    second = _render_reference()

    assert first.tobytes() == second.tobytes(), "同输入同 seed 必须得到完全一致的像素"

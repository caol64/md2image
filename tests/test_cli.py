import subprocess
import sys

import pytest

from md2image.cli import EXIT_INPUT_ERROR, EXIT_OK, main

TABLE = "| A | B |\n|---|---|\n| 1 | 2 |\n"


def test_list_themes(capsys):
    exit_code = main(["--list-themes"])

    assert exit_code == EXIT_OK
    assert "notebook" in capsys.readouterr().out


def test_render_file_to_default_output(tmp_path, monkeypatch):
    source = tmp_path / "table.md"
    source.write_text(TABLE, encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    assert main([str(source)]) == EXIT_OK
    assert (tmp_path / "table.png").exists()


def test_render_file_to_explicit_output(tmp_path):
    source = tmp_path / "table.md"
    source.write_text(TABLE, encoding="utf-8")
    target = tmp_path / "out" / "result.png"

    assert main([str(source), "-o", str(target)]) == EXIT_OK
    assert target.exists()


def test_stdin_input(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", __import__("io").StringIO(TABLE))
    target = tmp_path / "stdin.png"

    assert main(["-", "-o", str(target)]) == EXIT_OK
    assert target.exists()
    assert capsys.readouterr().out.strip() == str(target)


def test_webp_output(tmp_path):
    source = tmp_path / "table.md"
    source.write_text(TABLE, encoding="utf-8")
    target = tmp_path / "out.webp"

    assert main([str(source), "-o", str(target)]) == EXIT_OK
    assert target.read_bytes()[:4] == b"RIFF"


def test_highlight_rows_are_parsed(tmp_path):
    source = tmp_path / "table.md"
    source.write_text(TABLE, encoding="utf-8")

    assert main([str(source), "-o", str(tmp_path / "a.png"), "--highlight-rows", "0"]) == EXIT_OK


def test_highlight_rows_out_of_range_fails(tmp_path, capsys):
    source = tmp_path / "table.md"
    source.write_text(TABLE, encoding="utf-8")

    assert main([str(source), "-o", str(tmp_path / "a.png"), "--highlight-rows", "5"]) == EXIT_INPUT_ERROR
    assert "有效范围" in capsys.readouterr().err


def test_missing_file_reports_clean_error(tmp_path, capsys):
    assert main([str(tmp_path / "nope.md")]) == EXIT_INPUT_ERROR

    message = capsys.readouterr().err
    assert "找不到输入文件" in message
    assert "Traceback" not in message


def test_non_table_input_reports_clean_error(tmp_path, capsys):
    source = tmp_path / "plain.md"
    source.write_text("just text\n", encoding="utf-8")

    assert main([str(source)]) == EXIT_INPUT_ERROR
    assert "没有找到 Markdown 表格" in capsys.readouterr().err


def test_missing_input_argument_is_usage_error():
    with pytest.raises(SystemExit) as excinfo:
        main([])

    assert excinfo.value.code == 2


def test_config_override_file(tmp_path):
    source = tmp_path / "table.md"
    source.write_text(TABLE, encoding="utf-8")
    config = tmp_path / "override.yaml"
    config.write_text("canvas:\n  width: 1000\n", encoding="utf-8")
    target = tmp_path / "narrow.png"

    assert main([str(source), "-o", str(target), "--config", str(config)]) == EXIT_OK
    from PIL import Image

    with Image.open(target) as image:
        assert image.width == 1000


def test_cli_entry_point_runs():
    completed = subprocess.run(
        [sys.executable, "-m", "md2image.cli", "--list-themes"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0
    assert "notebook" in completed.stdout


def test_transparent_flag(tmp_path):
    source = tmp_path / "table.md"
    source.write_text(TABLE, encoding="utf-8")
    target = tmp_path / "transparent.png"

    assert main([str(source), "-o", str(target), "--transparent"]) == EXIT_OK
    from PIL import Image

    with Image.open(target) as image:
        assert image.mode == "RGBA"
        # getpixel 的返回类型随模式变化，用直方图确认存在全透明像素
        alpha = image.convert("RGBA").getchannel("A")
        assert alpha.histogram()[0] > 0, "透明图应该有完全透明的像素"

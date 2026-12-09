"""Cli（cli.py）の結合テスト。仕様メモの読み込みから出力までを1つのコマンドとして確かめる。"""

import subprocess
import sys
from pathlib import Path

import pytest

from testcase_generator.cli import main
from testcase_generator.generator import generate
from testcase_generator.parser import parse_spec
from testcase_generator.renderer import render

SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "spec_sample.md"

NO_HEADINGS_WARNING = "警告: 想定した見出しが見つからないため、全文を要確認事項として出力しました"


def _copy_sample(tmp_path: Path) -> Path:
    spec = tmp_path / "spec_sample.md"
    spec.write_bytes(SAMPLE.read_bytes())
    return spec


def _expected_output(text: str, source_name: str) -> str:
    return render(generate(parse_spec(text), source_name))


def test_sample_writes_default_output_next_to_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = _copy_sample(tmp_path)

    code = main([str(spec)])

    output = tmp_path / "spec_sample_testcases.md"
    assert code == 0
    assert output.exists()
    expected = _expected_output(SAMPLE.read_text(encoding="utf-8"), "spec_sample.md")
    assert output.read_bytes() == expected.encode("utf-8")
    captured = capsys.readouterr()
    assert captured.out == f"出力しました: {output}\n"
    assert captured.err == ""


def test_output_path_can_be_specified(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = _copy_sample(tmp_path)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    output = out_dir / "custom.md"

    code = main([str(spec), "-o", str(output)])

    assert code == 0
    assert output.exists()
    assert not (tmp_path / "spec_sample_testcases.md").exists()
    # 冒頭に記載する入力ファイル名は、パスではなくファイル名
    assert output.read_text(encoding="utf-8") == _expected_output(spec.read_text(encoding="utf-8"), "spec_sample.md")
    assert capsys.readouterr().out == f"出力しました: {output}\n"


def test_input_with_bom_is_read_as_utf8(tmp_path: Path) -> None:
    spec = tmp_path / "spec_sample.md"
    spec.write_bytes(b"\xef\xbb\xbf" + SAMPLE.read_bytes())

    assert main([str(spec)]) == 0

    output = tmp_path / "spec_sample_testcases.md"
    assert output.read_text(encoding="utf-8") == _expected_output(SAMPLE.read_text(encoding="utf-8"), "spec_sample.md")


def test_missing_input_file_is_an_error_without_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = tmp_path / "no_such_spec.md"

    code = main([str(spec)])

    assert code == 1
    assert list(tmp_path.iterdir()) == []
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.startswith("エラー: 仕様メモを読み込めません: ")
    assert "no_such_spec.md" in captured.err
    assert "（" in captured.err and captured.err.rstrip("\n").endswith("）")


def test_directory_as_input_is_an_error_without_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = tmp_path / "spec_dir.md"
    spec.mkdir()

    code = main([str(spec)])

    assert code == 1
    assert not (tmp_path / "spec_dir_testcases.md").exists()
    assert "エラー: 仕様メモを読み込めません: " in capsys.readouterr().err


def test_non_utf8_input_is_an_error_without_output(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = tmp_path / "sjis_spec.md"
    spec.write_bytes("## 入力項目と制約\n- メール：必須\n".encode("shift_jis"))
    before = spec.read_bytes()

    code = main([str(spec)])

    assert code == 1
    assert not (tmp_path / "sjis_spec_testcases.md").exists()
    err = capsys.readouterr().err
    assert err.startswith("エラー: 仕様メモを読み込めません: ")
    assert "sjis_spec.md" in err
    assert spec.read_bytes() == before


def test_partial_headings_warn_once_per_missing_heading(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = tmp_path / "partial.md"
    spec.write_text("## 入力項目と制約\n- メールアドレス：必須、メール形式\n", encoding="utf-8")

    code = main([str(spec)])

    assert code == 0
    assert (tmp_path / "partial_testcases.md").exists()
    assert capsys.readouterr().err.splitlines() == [
        "警告: 見出し「処理ルール」が見つかりません",
        "警告: 見出し「例外・エラー」が見つかりません",
    ]


def test_no_headings_warns_and_outputs_whole_text_as_pending(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = tmp_path / "plain.md"
    text = "ログイン画面のメモ。\nメールとパスワードを入れる。\n"
    spec.write_text(text, encoding="utf-8")

    code = main([str(spec)])

    assert code == 0
    output = tmp_path / "plain_testcases.md"
    content = output.read_text(encoding="utf-8")
    assert content == _expected_output(text, "plain.md")
    assert "想定した見出しが見つからないため、テストケースを生成していません。" in content
    assert capsys.readouterr().err.splitlines() == [NO_HEADINGS_WARNING]


def test_existing_output_is_not_overwritten(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = _copy_sample(tmp_path)
    output = tmp_path / "spec_sample_testcases.md"
    output.write_bytes(b"existing\n")

    code = main([str(spec)])

    assert code == 1
    assert output.read_bytes() == b"existing\n"
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        f"エラー: 出力先が既に存在します: {output}。上書きする場合は --force を指定してください\n"
    )


def test_input_file_is_not_modified(tmp_path: Path) -> None:
    spec = _copy_sample(tmp_path)
    before = spec.read_bytes()

    assert main([str(spec)]) == 0

    assert spec.read_bytes() == before


def test_missing_argument_exits_with_code_2(capsys: pytest.CaptureFixture[str]) -> None:
    # 引数の誤りは argparse の既定どおり SystemExit(2) で終わる（main は値を返さない）
    with pytest.raises(SystemExit) as exc_info:
        main([])

    assert exc_info.value.code == 2
    assert "SPEC_FILE" in capsys.readouterr().err


def test_python_dash_m_help_exits_0() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "testcase_generator", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0
    assert "SPEC_FILE" in result.stdout
    assert "-o" in result.stdout


SAME_PATH_ERROR = "エラー: 出力先に入力ファイルは指定できません\n"


def test_existing_output_is_replaced_with_force(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = _copy_sample(tmp_path)
    output = tmp_path / "spec_sample_testcases.md"
    output.write_bytes(b"existing\n")

    code = main([str(spec), "--force"])

    assert code == 0
    assert output.read_bytes() == _expected_output(SAMPLE.read_text(encoding="utf-8"), "spec_sample.md").encode("utf-8")
    captured = capsys.readouterr()
    assert captured.out == f"出力しました: {output}\n"
    assert captured.err == ""


def test_force_with_specified_output_replaces_it(tmp_path: Path) -> None:
    spec = _copy_sample(tmp_path)
    output = tmp_path / "custom.md"
    output.write_text("old content that is longer than nothing\n" * 50, encoding="utf-8")

    assert main([str(spec), "-o", str(output), "--force"]) == 0

    assert output.read_text(encoding="utf-8") == _expected_output(spec.read_text(encoding="utf-8"), "spec_sample.md")


def test_input_file_is_not_modified_with_force(tmp_path: Path) -> None:
    spec = _copy_sample(tmp_path)
    before = spec.read_bytes()
    (tmp_path / "spec_sample_testcases.md").write_bytes(b"existing\n")

    assert main([str(spec), "--force"]) == 0

    assert spec.read_bytes() == before


@pytest.mark.parametrize("force", [False, True], ids=["no-force", "force"])
def test_output_same_as_input_is_rejected(tmp_path: Path, capsys: pytest.CaptureFixture[str], force: bool) -> None:
    spec = _copy_sample(tmp_path)
    before = spec.read_bytes()
    argv = [str(spec), "-o", str(spec)] + (["--force"] if force else [])

    code = main(argv)

    assert code == 1
    assert spec.read_bytes() == before
    assert sorted(p.name for p in tmp_path.iterdir()) == ["spec_sample.md"]
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == SAME_PATH_ERROR


@pytest.mark.parametrize("force", [False, True], ids=["no-force", "force"])
def test_output_same_as_input_with_different_spelling_is_rejected(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], force: bool
) -> None:
    spec_dir = tmp_path / "dir"
    spec_dir.mkdir()
    spec = _copy_sample(spec_dir)
    before = spec.read_bytes()
    other_spelling = str(tmp_path / "dir" / ".." / "dir" / "spec_sample.md")
    argv = [str(spec), "-o", other_spelling] + (["--force"] if force else [])

    code = main(argv)

    assert code == 1
    assert spec.read_bytes() == before
    assert sorted(p.name for p in spec_dir.iterdir()) == ["spec_sample.md"]
    assert capsys.readouterr().err == SAME_PATH_ERROR


def test_output_symlink_to_input_is_rejected_with_force(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = _copy_sample(tmp_path)
    before = spec.read_bytes()
    link = tmp_path / "link.md"
    try:
        link.symlink_to(spec)
    except (OSError, NotImplementedError):
        pytest.skip("シンボリックリンクを作れない環境")

    code = main([str(spec), "-o", str(link), "--force"])

    assert code == 1
    assert spec.read_bytes() == before
    assert capsys.readouterr().err == SAME_PATH_ERROR


def test_output_hard_link_to_input_is_rejected_with_force(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = _copy_sample(tmp_path)
    before = spec.read_bytes()
    link = tmp_path / "hard.md"
    try:
        link.hardlink_to(spec)
    except (OSError, NotImplementedError):
        pytest.skip("ハードリンクを作れない環境")

    code = main([str(spec), "-o", str(link), "--force"])

    assert code == 1
    assert spec.read_bytes() == before
    assert capsys.readouterr().err == SAME_PATH_ERROR


def test_conflicting_constraints_do_not_crash(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = tmp_path / "memo.md"
    spec.write_text("## 入力項目と制約\n- 備考：最大0文字\n- 名前：10文字以上、最大5文字\n", encoding="utf-8")

    code = main([str(spec)])

    assert code == 0
    output = (tmp_path / "memo_testcases.md").read_text(encoding="utf-8")
    assert output.count("制約どうしが矛盾している、または制約を満たす値を作れない") == 2
    assert "Traceback" not in capsys.readouterr().err


# --- 出力ファイルを書き込めない場合（5.10） ---


def test_missing_output_directory_is_an_error_without_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = _copy_sample(tmp_path)
    output = tmp_path / "nodir" / "out.md"

    code = main([str(spec), "-o", str(output)])

    assert code == 1
    assert not output.exists()
    assert not output.parent.exists()
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == f"エラー: 出力先に書き込めません: {output}（出力先のフォルダが見つかりません）\n"


def test_missing_output_directory_with_force_is_the_same_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    spec = _copy_sample(tmp_path)
    output = tmp_path / "nodir" / "out.md"

    code = main([str(spec), "-o", str(output), "--force"])

    assert code == 1
    assert not output.exists()
    assert capsys.readouterr().err.startswith(f"エラー: 出力先に書き込めません: {output}（")


def test_directory_as_output_with_force_is_an_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    spec = _copy_sample(tmp_path)
    output = tmp_path / "outdir"
    output.mkdir()

    code = main([str(spec), "-o", str(output), "--force"])

    assert code == 1
    assert output.is_dir()
    assert capsys.readouterr().err == f"エラー: 出力先に書き込めません: {output}（ディレクトリです）\n"


def test_failure_while_writing_removes_partial_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import builtins
    import errno

    import testcase_generator.cli as cli

    class _FailingWriter:
        def __init__(self, file):
            self._file = file

        def __enter__(self):
            return self

        def __exit__(self, *exc_info):
            self._file.close()
            return False

        def write(self, text: str) -> int:
            self._file.write(text[:10])  # 途中まで書いてから失敗する
            self._file.flush()
            raise OSError(errno.ENOSPC, "No space left on device")

    real_open = builtins.open

    def fake_open(path, mode="r", *args, **kwargs):
        file = real_open(path, mode, *args, **kwargs)
        return _FailingWriter(file) if "x" in mode or "w" in mode else file

    monkeypatch.setattr(cli, "open", fake_open, raising=False)
    spec = _copy_sample(tmp_path)
    output = tmp_path / "out.md"

    code = main([str(spec), "-o", str(output)])

    assert code == 1
    assert not output.exists()
    assert capsys.readouterr().err == f"エラー: 出力先に書き込めません: {output}（No space left on device）\n"

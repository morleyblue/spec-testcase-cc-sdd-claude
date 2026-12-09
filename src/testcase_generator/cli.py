"""コマンドラインの入口。

``testcase-generator SPEC_FILE [-o OUTPUT] [--force]`` として、仕様メモの読み取り → 生成 → 書式化を
順に呼び出し、結果を Markdown ファイルに書き出す。警告・エラーは標準エラーに出し、
終了コードで結果を返す（正常 0、入出力の問題 1、引数の誤りは argparse の既定どおり 2）。
"""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from testcase_generator.generator import generate
from testcase_generator.parser import parse_spec
from testcase_generator.renderer import render

OUTPUT_SUFFIX = "_testcases.md"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="testcase-generator",
        description="仕様メモ（Markdown）からテストケース表の下書きを生成します。",
    )
    parser.add_argument("spec_file", metavar="SPEC_FILE", help="仕様メモのファイル（UTF-8）")
    parser.add_argument(
        "-o",
        "--output",
        metavar="OUTPUT",
        help=f"出力先のファイル（既定: 入力と同じ場所の〈入力名〉{OUTPUT_SUFFIX}）",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="出力先が既に存在する場合に上書きする",
    )
    return parser


def _read_reason(error: Exception) -> str:
    if isinstance(error, UnicodeDecodeError):
        return "UTF-8 として読み取れません"
    if isinstance(error, FileNotFoundError):
        return "ファイルが見つかりません"
    if isinstance(error, IsADirectoryError):
        return "ディレクトリです"
    if isinstance(error, PermissionError):
        return "読み取りの権限がありません"
    if isinstance(error, OSError) and error.strerror:
        return error.strerror
    return str(error)


def _write_reason(error: OSError) -> str:
    if isinstance(error, FileNotFoundError):
        return "出力先のフォルダが見つかりません"
    if isinstance(error, IsADirectoryError):
        return "ディレクトリです"
    if isinstance(error, PermissionError):
        return "書き込みの権限がありません"
    return error.strerror or str(error)


def _write_output(path: Path, content: str, *, force: bool) -> None:
    """出力ファイルを書く。既定は排他作成で、--force 指定時だけ上書きする（5.9）。改行は変換しない。

    開けない場合は OSError（既存なら FileExistsError）をそのまま送出する。開いた後に書き込みで失敗した
    場合は、作りかけのファイルを削除してから OSError を送出する（5.10）。
    """
    mode = "w" if force else "x"
    file = open(path, mode, encoding="utf-8", newline="")
    try:
        with file as f:
            f.write(content)
    except OSError:
        try:
            os.remove(path)
        except OSError:
            pass  # 削除できなくても、元の書き込みエラーを報告する
        raise


def _read_spec(path: Path) -> str:
    # 読み取り専用で開く（1.5）。BOM 付き UTF-8 も受け付ける。
    with open(path, encoding="utf-8-sig", newline="") as f:
        return f.read()


def _is_same_file(spec_path: Path, output_path: Path) -> bool:
    """出力先が入力ファイルと同じファイルを指すかを判定する（1.5）。

    表記の違い（``..`` など）は解決後のパスで、シンボリックリンクやハードリンクは
    両方が存在するときに ``os.path.samefile`` で判定する。
    """
    if spec_path.resolve() == output_path.resolve():
        return True
    try:
        return os.path.samefile(spec_path, output_path)
    except OSError:
        # どちらかが存在しない・調べられない場合は同じファイルではない
        return False


def main(argv: Sequence[str] | None = None) -> int:
    """コマンドを実行し、終了コードを返す。引数の誤りは argparse が SystemExit(2) で終える。"""
    args = _build_parser().parse_args(argv)
    spec_path = Path(args.spec_file)
    output_path = Path(args.output) if args.output is not None else spec_path.with_name(spec_path.stem + OUTPUT_SUFFIX)

    # 入力ファイルを書き換えないよう、読み込みより前に出力先との同一性を確かめる（1.5）。
    # --force の有無に関係なく拒否する。
    if _is_same_file(spec_path, output_path):
        print("エラー: 出力先に入力ファイルは指定できません", file=sys.stderr)
        return 1

    try:
        text = _read_spec(spec_path)
    except (OSError, UnicodeDecodeError) as error:
        print(f"エラー: 仕様メモを読み込めません: {args.spec_file}（{_read_reason(error)}）", file=sys.stderr)
        return 1

    spec = parse_spec(text)
    if not spec.found_any_heading:
        print("警告: 想定した見出しが見つからないため、全文を要確認事項として出力しました", file=sys.stderr)
    else:
        for heading in spec.missing_headings:
            print(f"警告: 見出し「{heading}」が見つかりません", file=sys.stderr)

    content = render(generate(spec, spec_path.name))

    try:
        _write_output(output_path, content, force=args.force)
    except FileExistsError:
        print(
            f"エラー: 出力先が既に存在します: {output_path}。上書きする場合は --force を指定してください",
            file=sys.stderr,
        )
        return 1
    except OSError as error:
        # フォルダがない・権限がないなど。トレースバックを出さずに理由を示す（5.10）。
        print(f"エラー: 出力先に書き込めません: {output_path}（{_write_reason(error)}）", file=sys.stderr)
        return 1

    print(f"出力しました: {output_path}")
    return 0

"""コマンドラインの入口。

``testcase-generator SPEC_FILE [-o OUTPUT]`` として、仕様メモの読み取り → 生成 → 書式化を
順に呼び出し、結果を Markdown ファイルに書き出す。警告・エラーは標準エラーに出し、
終了コードで結果を返す（正常 0、入出力の問題 1、引数の誤りは argparse の既定どおり 2）。
"""

import argparse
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


def _read_spec(path: Path) -> str:
    # 読み取り専用で開く（1.5）。BOM 付き UTF-8 も受け付ける。
    with open(path, encoding="utf-8-sig", newline="") as f:
        return f.read()


def main(argv: Sequence[str] | None = None) -> int:
    """コマンドを実行し、終了コードを返す。引数の誤りは argparse が SystemExit(2) で終える。"""
    args = _build_parser().parse_args(argv)
    spec_path = Path(args.spec_file)
    output_path = Path(args.output) if args.output is not None else spec_path.with_name(spec_path.stem + OUTPUT_SUFFIX)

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
        # 排他作成で書き込み、既存の出力先は上書きしない（5.9）。改行は変換せずそのまま書く。
        with open(output_path, "x", encoding="utf-8", newline="") as f:
            f.write(content)
    except FileExistsError:
        print(
            f"エラー: 出力先が既に存在します: {output_path}。上書きする場合は --force を指定してください",
            file=sys.stderr,
        )
        return 1

    print(f"出力しました: {output_path}")
    return 0

"""MarkdownRenderer: GenerationResult を出力 Markdown 文字列に変換する（1.4、5.1、5.7、5.8、6.2、6.3、6.5）。

生成日時・実行環境などの可変情報は含めず、同じ入力からは常に同じ文字列を返す（5.7）。
"""

from __future__ import annotations

from .models import GenerationResult, Viewpoint

_CASE_HEADER = "| ID | 観点 | 事前条件 | 入力 | 期待結果 | 優先度 |"
_CASE_SEPARATOR = "|----|------|----------|------|----------|--------|"
_PENDING_HEADER = "| No | 該当する記述 | 確認が必要な理由 | 関係するケース |"
_PENDING_SEPARATOR = "|----|--------------|------------------|----------------|"
_NO_TABLE_MESSAGE = "想定した見出しが見つからないため、テストケースを生成していません。"
_NO_PENDING_MESSAGE = "要確認事項なし"
_RELATED_SEPARATOR = "、"


def _cell(text: str) -> str:
    """表のセル用に `|` と改行をエスケープする。"""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.replace("|", "\\|").replace("\n", "<br>")


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(_cell(c) for c in cells) + " |"


def render(result: GenerationResult) -> str:
    counts = {vp: 0 for vp in Viewpoint}
    for case in result.cases:
        counts[case.viewpoint] += 1
    count_text = " / ".join(f"{vp.value} {counts[vp]}件" for vp in Viewpoint)

    lines = [
        f"# テストケース表（下書き）: {result.source_name}",
        "",
        "> この表は testcase-generator が生成した下書きです。人間のレビューを前提としています。",
        "> 入力値の `a×N` は、a を N 文字並べた値を表します。",
        "",
        f"- 入力: {result.source_name}",
        f"- ケース数: {count_text}（合計 {len(result.cases)}件）",
        "",
        "## テストケース",
        "",
    ]

    if result.table_available:
        lines += [_CASE_HEADER, _CASE_SEPARATOR]
        lines += [
            _row(
                [
                    case.case_id,
                    case.viewpoint.value,
                    case.precondition,
                    case.input,
                    case.expected,
                    case.priority.value,
                ]
            )
            for case in result.cases
        ]
    else:
        lines.append(_NO_TABLE_MESSAGE)

    lines += ["", "## 要確認事項", ""]
    if result.pending:
        lines += [_PENDING_HEADER, _PENDING_SEPARATOR]
        for no, item in enumerate(result.pending, start=1):
            related = _RELATED_SEPARATOR.join(item.related_case_ids) or "-"
            lines.append(_row([str(no), item.source_text, item.reason.value, related]))
    else:
        lines.append(_NO_PENDING_MESSAGE)

    return "\n".join(lines) + "\n"

"""MarkdownRenderer（renderer.py）のテスト: 出力 Markdown の書式（1.4、5.1、5.7、5.8、6.2、6.3、6.5）。"""

from testcase_generator.models import (
    CaseKind,
    GeneratedCase,
    GenerationResult,
    PendingItem,
    PendingReason,
)
from testcase_generator.renderer import render

TABLE_HEADER = "| ID | 観点 | 事前条件 | 入力 | 期待結果 | 優先度 |"
TABLE_SEPARATOR = "|----|------|----------|------|----------|--------|"
PENDING_HEADER = "| No | 該当する記述 | 確認が必要な理由 | 関係するケース |"
PENDING_SEPARATOR = "|----|--------------|------------------|----------------|"
NO_TABLE_MESSAGE = "想定した見出しが見つからないため、テストケースを生成していません。"


def _case(case_id: str, kind: CaseKind, *, pre: str = "-", inp: str = "-", exp: str = "-") -> GeneratedCase:
    return GeneratedCase(case_id=case_id, kind=kind, precondition=pre, input=inp, expected=exp)


CASES = (
    _case(
        "TC-001",
        CaseKind.NORMAL,
        pre="他の入力項目には有効な値を入力する",
        inp="メールアドレス = user@example.com",
        exp="ログイン成功",
    ),
    _case("TC-002", CaseKind.REQUIRED_MISSING, inp="メールアドレス = （未入力）", exp="メールアドレスを入力してください"),
    _case("TC-003", CaseKind.FORMAT_INVALID, inp="メールアドレス = userexample.com", exp="要確認"),
    _case("TC-004", CaseKind.BOUNDARY, inp="パスワード = a×7（7文字）", exp="要確認"),
    _case("TC-005", CaseKind.BOUNDARY, inp="パスワード = a×8（8文字）", exp="ログイン成功"),
)

PENDING = (
    PendingItem("電話番号：未定", PendingReason.MARKED_UNDECIDED),
    PendingItem("TC-003 の期待結果", PendingReason.EXPECTED_UNKNOWN, ("TC-003",)),
    PendingItem("TC-004 の期待結果", PendingReason.EXPECTED_UNKNOWN, ("TC-004", "TC-005")),
)

RESULT = GenerationResult(source_name="spec_sample.md", cases=CASES, pending=PENDING, table_available=True)


def test_full_output_matches_design_format() -> None:
    expected = "\n".join(
        [
            "# テストケース表（下書き）: spec_sample.md",
            "",
            "> この表は testcase-generator が生成した下書きです。人間のレビューを前提としています。",
            "> 入力値の `a×N` は、a を N 文字並べた値を表します。",
            "",
            "- 入力: spec_sample.md",
            "- ケース数: 正常系 1件 / 異常系 2件 / 境界値 2件（合計 5件）",
            "",
            "## テストケース",
            "",
            TABLE_HEADER,
            TABLE_SEPARATOR,
            "| TC-001 | 正常系 | 他の入力項目には有効な値を入力する | メールアドレス = user@example.com | ログイン成功 | 中 |",
            "| TC-002 | 異常系 | - | メールアドレス = （未入力） | メールアドレスを入力してください | 高 |",
            "| TC-003 | 異常系 | - | メールアドレス = userexample.com | 要確認 | 中 |",
            "| TC-004 | 境界値 | - | パスワード = a×7（7文字） | 要確認 | 高 |",
            "| TC-005 | 境界値 | - | パスワード = a×8（8文字） | ログイン成功 | 高 |",
            "",
            "## 要確認事項",
            "",
            PENDING_HEADER,
            PENDING_SEPARATOR,
            "| 1 | 電話番号：未定 | 仕様メモに未定・要確認と書かれている | - |",
            "| 2 | TC-003 の期待結果 | 期待結果（メッセージや振る舞い）が仕様メモに書かれていない | TC-003 |",
            "| 3 | TC-004 の期待結果 | 期待結果（メッセージや振る舞い）が仕様メモに書かれていない | TC-004、TC-005 |",
        ]
    ) + "\n"
    assert render(RESULT) == expected


def test_table_has_six_column_header_and_separator() -> None:
    lines = render(RESULT).splitlines()
    i = lines.index(TABLE_HEADER)
    assert lines[i + 1] == TABLE_SEPARATOR
    assert lines[i - 2] == "## テストケース"


def test_intro_mentions_draft_source_name_and_counts() -> None:
    out = render(GenerationResult(source_name="memo.md", cases=CASES[:1], pending=(), table_available=True))
    lines = out.splitlines()
    assert lines[0] == "# テストケース表（下書き）: memo.md"
    assert "人間のレビューを前提としています" in lines[2]
    assert "- 入力: memo.md" in lines
    assert "- ケース数: 正常系 1件 / 異常系 0件 / 境界値 0件（合計 1件）" in lines


def test_pending_section_is_last_and_separate() -> None:
    out = render(RESULT)
    assert out.index("## 要確認事項") > out.index(TABLE_HEADER)
    assert out.rstrip("\n").splitlines()[-1].startswith("| 3 |")


def test_no_pending_shows_message_instead_of_table() -> None:
    out = render(GenerationResult(source_name="a.md", cases=CASES, pending=(), table_available=True))
    assert PENDING_HEADER not in out
    assert out.endswith("## 要確認事項\n\n要確認事項なし\n")


def test_cells_escape_pipe_and_newline() -> None:
    case = _case("TC-001", CaseKind.NORMAL, pre="a|b", inp="x\ny", exp="p\r\nq|r")
    pending = PendingItem("条件 | 結果\n次の行", PendingReason.UNRECOGNIZED_LINE)
    out = render(GenerationResult(source_name="a.md", cases=(case,), pending=(pending,), table_available=True))
    assert "| TC-001 | 正常系 | a\\|b | x<br>y | p<br>q\\|r | 中 |" in out
    assert "| 1 | 条件 \\| 結果<br>次の行 | 行の書き方を読み取れない | - |" in out


def test_no_headings_result_shows_message_only_and_full_text_pending() -> None:
    full_text = "ログイン画面のメモ\n| 区切り |\n\n最後の行"
    result = GenerationResult(
        source_name="nohead.md",
        cases=(),
        pending=(PendingItem(full_text, PendingReason.NO_HEADINGS),),
        table_available=False,
    )
    out = render(result)
    assert TABLE_HEADER not in out
    assert "## テストケース\n\n" + NO_TABLE_MESSAGE + "\n\n## 要確認事項\n" in out
    assert "- ケース数: 正常系 0件 / 異常系 0件 / 境界値 0件（合計 0件）" in out
    assert (
        "| 1 | ログイン画面のメモ<br>\\| 区切り \\|<br><br>最後の行"
        " | 想定した見出しが1つもないため、仕様メモ全体を読み取れない | - |"
    ) in out


def test_output_is_deterministic_and_ends_with_single_newline() -> None:
    first = render(RESULT)
    assert first == render(RESULT)
    assert first.endswith("\n") and not first.endswith("\n\n")
    empty = render(GenerationResult(source_name="a.md", cases=(), pending=(), table_available=False))
    assert empty.endswith("要確認事項なし\n") and not empty.endswith("\n\n")

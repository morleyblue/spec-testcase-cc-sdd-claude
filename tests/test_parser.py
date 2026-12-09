"""SpecParser（parser.py）のテスト: 見出しによるセクション分割、箇条書き行、未定マーカー（1.1、1.3、1.4、6.1）。"""

from pathlib import Path

import pytest

from testcase_generator.models import PendingItem, PendingReason
from testcase_generator.parser import EXPECTED_HEADINGS, UNDECIDED_MARKERS, parse_spec

SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "spec_sample.md"
LOCK_LINE = "※失敗が何回続いたらロックするかは未定（要確認にしたい例）"


def test_constants_follow_design():
    assert EXPECTED_HEADINGS == ("入力項目と制約", "処理ルール", "例外・エラー")
    assert UNDECIDED_MARKERS == ("未定", "要確認", "TBD")


def test_sample_spec_reads_all_three_sections():
    text = SAMPLE.read_text(encoding="utf-8")
    spec = parse_spec(text)
    assert spec.found_any_heading is True
    assert spec.missing_headings == ()
    assert spec.full_text == text


def test_sample_lock_line_becomes_marked_undecided():
    spec = parse_spec(SAMPLE.read_text(encoding="utf-8"))
    undecided = [p for p in spec.pending if p.reason is PendingReason.MARKED_UNDECIDED]
    assert undecided == [PendingItem(source_text=LOCK_LINE, reason=PendingReason.MARKED_UNDECIDED)]
    # 未定の行は読み取れない行としては扱わない
    assert all(p.reason is not PendingReason.UNRECOGNIZED_LINE for p in spec.pending)


def test_partial_missing_headings_recorded_in_expected_order():
    text = "## 例外・エラー\n- A → 「B」\n"
    spec = parse_spec(text)
    assert spec.found_any_heading is True
    assert spec.missing_headings == ("入力項目と制約", "処理ルール")


def test_missing_headings_order_follows_expected_not_document():
    text = "## 例外・エラー\n\n## 入力項目と制約\n"
    spec = parse_spec(text)
    assert spec.missing_headings == ("処理ルール",)


def test_no_headings_keeps_full_text_and_no_pending():
    text = "ログイン画面のメモ\n- メールアドレスは必須（未定）\nTBD\n"
    spec = parse_spec(text)
    assert spec.found_any_heading is False
    assert spec.missing_headings == EXPECTED_HEADINGS
    assert spec.full_text == text
    assert spec.pending == ()
    assert spec.items == () and spec.condition_rules == ()
    assert spec.display_rules == () and spec.error_rules == ()


def test_only_unexpected_headings_counts_as_no_headings():
    text = "# 仕様メモ\n## 概要\n- 未定の話\n"
    spec = parse_spec(text)
    assert spec.found_any_heading is False
    assert spec.pending == ()


@pytest.mark.parametrize("hashes", ["#", "##", "###", "####", "#####", "######"])
def test_heading_depth_does_not_matter(hashes):
    spec = parse_spec(f"{hashes} 処理ルール\n- 内容は未定\n")
    assert spec.found_any_heading is True
    assert spec.missing_headings == ("入力項目と制約", "例外・エラー")
    assert spec.pending == (PendingItem("内容は未定", PendingReason.MARKED_UNDECIDED),)


def test_heading_name_surrounding_spaces_are_ignored_but_must_match_exactly():
    spec = parse_spec("##   処理ルール   \n")
    assert spec.missing_headings == ("入力項目と制約", "例外・エラー")
    spec = parse_spec("## 処理ルール（補足）\n")
    assert spec.found_any_heading is False


def test_seven_hashes_or_no_space_is_not_a_heading():
    spec = parse_spec("####### 処理ルール\n#処理ルール\n")
    assert spec.found_any_heading is False


def test_unexpected_heading_body_is_ignored():
    text = (
        "# 仕様メモ\n"
        "前書きの文章（未定）\n"
        "## 処理ルール\n"
        "- ルールA は TBD\n"
        "## 備考\n"
        "- 備考は未定\n"
        "自由な文章\n"
        "## 例外・エラー\n"
        "- 例外B は要確認\n"
    )
    spec = parse_spec(text)
    assert [p.source_text for p in spec.pending] == ["ルールA は TBD", "例外B は要確認"]


def test_non_bullet_line_in_section_is_unrecognized_line():
    text = "## 入力項目と制約\n\nメールアドレスは必須\n- メールアドレス：必須\n* パスワード：必須\n"
    spec = parse_spec(text)
    assert spec.pending == (PendingItem("メールアドレスは必須", PendingReason.UNRECOGNIZED_LINE),)


def test_bullet_without_space_is_not_a_bullet():
    spec = parse_spec("## 処理ルール\n-ハイフン直後に空白なし\n")
    assert spec.pending == (PendingItem("-ハイフン直後に空白なし", PendingReason.UNRECOGNIZED_LINE),)


def test_empty_and_whitespace_lines_are_ignored():
    spec = parse_spec("## 処理ルール\n\n   \n\t\n")
    assert spec.pending == ()


@pytest.mark.parametrize("marker", ["未定", "要確認", "TBD", "tbd", "Tbd"])
def test_undecided_markers_including_case_insensitive_tbd(marker):
    spec = parse_spec(f"## 例外・エラー\n- 上限回数は{marker}\n")
    assert spec.pending == (PendingItem(f"上限回数は{marker}", PendingReason.MARKED_UNDECIDED),)


def test_undecided_check_applies_to_non_bullet_lines_before_unrecognized():
    spec = parse_spec("## 処理ルール\nこの節は全体が未定\n")
    assert spec.pending == (PendingItem("この節は全体が未定", PendingReason.MARKED_UNDECIDED),)


def test_undecided_lines_produce_no_items_or_rules():
    text = (
        "## 入力項目と制約\n- 氏名：必須、TBD\n"
        "## 処理ルール\n- 3回失敗したら未定\n"
        "## 例外・エラー\n- 未定 → 「エラー」\n"
    )
    spec = parse_spec(text)
    assert spec.items == ()
    assert spec.condition_rules == ()
    assert spec.display_rules == ()
    assert spec.error_rules == ()
    assert len(spec.pending) == 3
    assert {p.reason for p in spec.pending} == {PendingReason.MARKED_UNDECIDED}


def test_pending_follows_source_order_across_sections():
    text = (
        "## 例外・エラー\n- 一つ目は未定\n二つ目の文章\n"
        "## 入力項目と制約\n三つ目の文章\n- 四つ目は要確認\n"
    )
    spec = parse_spec(text)
    assert [p.source_text for p in spec.pending] == ["一つ目は未定", "二つ目の文章", "三つ目の文章", "四つ目は要確認"]
    assert [p.reason for p in spec.pending] == [
        PendingReason.MARKED_UNDECIDED,
        PendingReason.UNRECOGNIZED_LINE,
        PendingReason.UNRECOGNIZED_LINE,
        PendingReason.MARKED_UNDECIDED,
    ]


def test_crlf_line_endings_are_handled():
    text = "## 処理ルール\r\n- 回数は未定\r\n"
    spec = parse_spec(text)
    assert spec.missing_headings == ("入力項目と制約", "例外・エラー")
    assert spec.pending == (PendingItem("回数は未定", PendingReason.MARKED_UNDECIDED),)
    assert spec.full_text == text


def test_parser_does_not_import_generator():
    import testcase_generator.parser as parser

    source = Path(parser.__file__).read_text(encoding="utf-8")
    assert "generator" not in source.replace("testcase_generator", "")

"""SpecParser（parser.py）のテスト: 見出しによるセクション分割、箇条書き行、未定マーカー、入力項目行と制約（1.1、1.3、1.4、2.1〜2.3、6.1）。"""

from pathlib import Path

import pytest

from testcase_generator.models import (
    ConditionRule,
    Constraint,
    ConstraintKind,
    DisplayRule,
    ErrorRule,
    InputItem,
    PendingItem,
    PendingReason,
)
from testcase_generator.parser import EXPECTED_HEADINGS, RULE_CONJUNCTIONS, UNDECIDED_MARKERS, parse_spec

SAMPLE = Path(__file__).resolve().parent.parent / "examples" / "spec_sample.md"
LOCK_LINE = "※失敗が何回続いたらロックするかは未定（要確認にしたい例）"
REQUIRED = Constraint(ConstraintKind.REQUIRED)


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


def test_undecided_lines_and_constraints_produce_no_rules_or_constraints():
    text = (
        "## 入力項目と制約\n- 氏名：必須、TBD\n"
        "## 処理ルール\n- 3回失敗したら未定\n"
        "## 例外・エラー\n- 未定 → 「エラー」\n"
    )
    spec = parse_spec(text)
    # 未定の制約は制約にならない（項目と他の制約は残る）
    assert spec.items == (InputItem("氏名", (REQUIRED,), "氏名：必須、TBD"),)
    assert spec.pending[0] == PendingItem("氏名：TBD", PendingReason.MARKED_UNDECIDED)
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


# --- 入力項目の行と制約（2.1、2.2、2.3、6.1） ---



def _items_section(*lines: str):
    return parse_spec("## 入力項目と制約\n" + "".join(f"{line}\n" for line in lines))


def test_sample_spec_yields_two_items_with_four_constraint_kinds():
    spec = parse_spec(SAMPLE.read_text(encoding="utf-8"))
    assert spec.items == (
        InputItem(
            name="メールアドレス",
            constraints=(
                REQUIRED,
                Constraint(ConstraintKind.FORMAT, format_name="メール"),
                Constraint(ConstraintKind.MAX_LENGTH, length=100),
            ),
            source_line="メールアドレス：必須、メール形式、最大100文字",
        ),
        InputItem(
            name="パスワード",
            constraints=(
                REQUIRED,
                Constraint(ConstraintKind.MIN_LENGTH, length=8),
                Constraint(ConstraintKind.MAX_LENGTH, length=64),
            ),
            source_line="パスワード：必須、8文字以上、最大64文字",
        ),
    )
    # 入力項目のセクションからは要確認事項が出ない（サンプルの要確認はロック回数の行だけ）
    assert [p.source_text for p in spec.pending] == [LOCK_LINE]


@pytest.mark.parametrize("text", ["100文字以下", "100文字以内", "最大100文字"])
def test_max_length_variants(text):
    spec = _items_section(f"- 氏名：{text}")
    assert spec.items[0].constraints == (Constraint(ConstraintKind.MAX_LENGTH, length=100),)
    assert spec.pending == ()


def test_format_name_is_text_before_keishiki():
    spec = _items_section("- 電話：電話番号形式")
    assert spec.items[0].constraints == (Constraint(ConstraintKind.FORMAT, format_name="電話番号"),)


def test_half_width_colon_and_comma_are_accepted_and_spaces_trimmed():
    spec = _items_section("* 氏名 : 必須 , 2文字以上、 最大20文字 ")
    assert spec.items == (
        InputItem(
            name="氏名",
            constraints=(
                REQUIRED,
                Constraint(ConstraintKind.MIN_LENGTH, length=2),
                Constraint(ConstraintKind.MAX_LENGTH, length=20),
            ),
            source_line="氏名 : 必須 , 2文字以上、 最大20文字",
        ),
    )
    assert spec.pending == ()


def test_unrecognized_constraint_goes_to_pending_and_others_stay_valid():
    spec = _items_section("- 氏名：必須、全角のみ、最大20文字")
    assert spec.items == (
        InputItem(
            name="氏名",
            constraints=(REQUIRED, Constraint(ConstraintKind.MAX_LENGTH, length=20)),
            source_line="氏名：必須、全角のみ、最大20文字",
        ),
    )
    assert spec.pending == (PendingItem("氏名：全角のみ", PendingReason.UNRECOGNIZED_CONSTRAINT),)


def test_undecided_marker_is_judged_per_constraint():
    spec = _items_section("- 氏名：必須、最大文字数は未定、2文字以上、形式はTBD")
    assert spec.items == (
        InputItem(
            name="氏名",
            constraints=(REQUIRED, Constraint(ConstraintKind.MIN_LENGTH, length=2)),
            source_line="氏名：必須、最大文字数は未定、2文字以上、形式はTBD",
        ),
    )
    assert spec.pending == (
        PendingItem("氏名：最大文字数は未定", PendingReason.MARKED_UNDECIDED),
        PendingItem("氏名：形式はTBD", PendingReason.MARKED_UNDECIDED),
    )


def test_undecided_constraint_is_not_read_as_constraint_even_if_pattern_matches():
    # 「要確認形式」は (.+)形式 に当てはまるが、未定マーカーの判定を先に行う
    spec = _items_section("- 氏名：必須、要確認形式")
    assert spec.items[0].constraints == (REQUIRED,)
    assert spec.pending == (PendingItem("氏名：要確認形式", PendingReason.MARKED_UNDECIDED),)


def test_item_name_with_marker_makes_whole_line_undecided():
    spec = _items_section("- 項目名は未定：必須、最大10文字")
    assert spec.items == ()
    assert spec.pending == (PendingItem("項目名は未定：必須、最大10文字", PendingReason.MARKED_UNDECIDED),)


def test_item_with_no_recognized_constraint_is_still_emitted():
    spec = _items_section("- 備考：自由入力、文字数はTBD")
    assert spec.items == (InputItem("備考", (), "備考：自由入力、文字数はTBD"),)
    assert spec.pending == (
        PendingItem("備考：自由入力", PendingReason.UNRECOGNIZED_CONSTRAINT),
        PendingItem("備考：文字数はTBD", PendingReason.MARKED_UNDECIDED),
    )


def test_line_without_colon_is_unrecognized_line():
    spec = _items_section("- メールアドレスは必須")
    assert spec.items == ()
    assert spec.pending == (PendingItem("メールアドレスは必須", PendingReason.UNRECOGNIZED_LINE),)


def test_line_without_colon_but_with_marker_is_undecided():
    spec = _items_section("- 入力項目は未定")
    assert spec.pending == (PendingItem("入力項目は未定", PendingReason.MARKED_UNDECIDED),)


@pytest.mark.parametrize("line", ["- ：必須", "- 氏名：", "- 氏名：、 ,"])
def test_empty_name_or_empty_constraints_is_unrecognized_line(line):
    spec = _items_section(line)
    assert spec.items == ()
    assert spec.pending == (PendingItem(line[2:], PendingReason.UNRECOGNIZED_LINE),)


def test_items_keep_source_order_and_pending_interleaves_in_order():
    spec = _items_section("- A：必須", "- B：謎", "- C：最大5文字")
    assert [i.name for i in spec.items] == ["A", "B", "C"]
    assert spec.items[1].constraints == ()
    assert spec.pending == (PendingItem("B：謎", PendingReason.UNRECOGNIZED_CONSTRAINT),)


def test_other_sections_keep_whole_line_undecided_check():
    spec = parse_spec("## 処理ルール\n- 氏名：必須、未定\n")
    assert spec.items == ()
    assert spec.pending == (PendingItem("氏名：必須、未定", PendingReason.MARKED_UNDECIDED),)


# --- 処理ルール行・例外行（3.3、要件 4.1、4.2、4.3）---


def _rules_section(*lines: str):
    return parse_spec("## 処理ルール\n" + "\n".join(lines) + "\n")


def _errors_section(*lines: str):
    return parse_spec("## 例外・エラー\n" + "\n".join(lines) + "\n")


def test_rule_conjunctions_follow_design():
    assert RULE_CONJUNCTIONS == ("たら", "れば", "場合は", "場合", "ときは", "とき")


def test_sample_spec_reads_rules_and_errors():
    spec = parse_spec(SAMPLE.read_text(encoding="utf-8"))
    assert spec.condition_rules == (
        ConditionRule(source_line="登録済みのメールアドレスとパスワードが一致したらログイン成功", result="ログイン成功"),
    )
    assert spec.display_rules == (
        DisplayRule(source_line="パスワードは画面に表示しない", statement="パスワードは画面に表示しない"),
    )
    assert spec.error_rules == (
        ErrorRule("メールアドレス未入力 → 「メールアドレスを入力してください」", "メールアドレス未入力", "メールアドレスを入力してください"),
        ErrorRule("パスワード未入力 → 「パスワードを入力してください」", "パスワード未入力", "パスワードを入力してください"),
        ErrorRule(
            "一致するユーザーがいない → 「メールアドレスまたはパスワードが正しくありません」",
            "一致するユーザーがいない",
            "メールアドレスまたはパスワードが正しくありません",
        ),
    )
    # 矢印のないロック回数の行は「読み取れない行」ではなく「未定」になり、サンプルの要確認事項はその1件だけ
    assert spec.pending == (PendingItem(LOCK_LINE, PendingReason.MARKED_UNDECIDED),)


def test_display_rule_takes_priority_over_conjunction():
    spec = _rules_section("- エラーの場合はメッセージを表示する")
    assert spec.display_rules == (DisplayRule("エラーの場合はメッセージを表示する", "エラーの場合はメッセージを表示する"),)
    assert spec.condition_rules == ()
    assert spec.pending == ()


@pytest.mark.parametrize(
    ("line", "result"),
    [
        ("一致したらログイン成功", "ログイン成功"),
        ("条件を満たせば通知する", None),  # 「れば」ではないので読み取れない（下で別に確認）
        ("一致すればログイン成功", "ログイン成功"),
        ("一致した場合はログイン成功", "ログイン成功"),
        ("一致した場合、ログイン成功", "ログイン成功"),
        ("一致したときはログイン成功", "ログイン成功"),
        ("一致したとき ログイン成功", "ログイン成功"),
    ],
)
def test_condition_rule_result_is_text_after_conjunction(line, result):
    spec = _rules_section(f"- {line}")
    if result is None:
        assert spec.condition_rules == ()
        assert spec.pending == (PendingItem(line, PendingReason.UNRECOGNIZED_LINE),)
    else:
        assert spec.condition_rules == (ConditionRule(source_line=line, result=result),)
        assert spec.pending == ()


def test_condition_rule_uses_earliest_conjunction_in_line():
    # 「とき」より前に「たら」が現れる。設計の並び順ではなく行内の位置で決める
    spec = _rules_section("- 失敗したらロックし、解除したときは通知する")
    assert spec.condition_rules == (
        ConditionRule("失敗したらロックし、解除したときは通知する", "ロックし、解除したときは通知する"),
    )
    spec = _rules_section("- 失敗したときにロックされていたら通知する")
    assert spec.condition_rules[0].result == "にロックされていたら通知する"


def test_rule_without_display_or_conjunction_is_unrecognized_line():
    spec = _rules_section("- ログイン成功でホームへ遷移")
    assert spec.condition_rules == ()
    assert spec.display_rules == ()
    assert spec.pending == (PendingItem("ログイン成功でホームへ遷移", PendingReason.UNRECOGNIZED_LINE),)


@pytest.mark.parametrize("line", ["一致したら", "一致したら、", "場合はログイン成功"])
def test_condition_rule_without_condition_or_result_is_unrecognized_line(line):
    spec = _rules_section(f"- {line}")
    assert spec.condition_rules == ()
    assert spec.pending == (PendingItem(line, PendingReason.UNRECOGNIZED_LINE),)


def test_rules_keep_source_order():
    spec = _rules_section("- Aしたら成功1", "- 画面に表示する1", "- Bしたら成功2", "- 画面に表示する2")
    assert [r.result for r in spec.condition_rules] == ["成功1", "成功2"]
    assert [r.statement for r in spec.display_rules] == ["画面に表示する1", "画面に表示する2"]


def test_undecided_rule_line_is_undecided_even_if_it_has_display():
    spec = _rules_section("- 表示するかは未定")
    assert spec.display_rules == ()
    assert spec.pending == (PendingItem("表示するかは未定", PendingReason.MARKED_UNDECIDED),)


def test_error_line_with_ascii_arrow():
    spec = _errors_section("* 桁数超過->「桁数が多すぎます」")
    assert spec.error_rules == (ErrorRule("桁数超過->「桁数が多すぎます」", "桁数超過", "桁数が多すぎます"),)


def test_error_message_without_brackets_is_kept_verbatim():
    spec = _errors_section("- 通信エラー → 時間をおいて再度お試しください。")
    assert spec.error_rules == (
        ErrorRule("通信エラー → 時間をおいて再度お試しください。", "通信エラー", "時間をおいて再度お試しください。"),
    )


def test_error_message_strips_only_outer_bracket_pair():
    spec = _errors_section("- 期限切れ → 「「再ログイン」してください 」")
    assert spec.error_rules[0].message == "「再ログイン」してください "
    # 片側だけの鉤括弧は除かない
    spec = _errors_section("- 期限切れ → 「再ログインしてください")
    assert spec.error_rules[0].message == "「再ログインしてください"


def test_error_line_splits_on_first_arrow_only():
    spec = _errors_section("- A → 「B → C」")
    assert spec.error_rules == (ErrorRule("A → 「B → C」", "A", "B → C"),)
    spec = _errors_section("- A -> 「B → C」")
    assert spec.error_rules == (ErrorRule("A -> 「B → C」", "A", "B → C"),)


@pytest.mark.parametrize("line", ["メールアドレス未入力", "→ 「メッセージ」", "条件だけ → ", "条件 → 「」"])
def test_error_line_without_arrow_or_parts_is_unrecognized_line(line):
    spec = _errors_section(f"- {line}")
    assert spec.error_rules == ()
    assert spec.pending == (PendingItem(line.strip(), PendingReason.UNRECOGNIZED_LINE),)


def test_errors_keep_source_order():
    spec = _errors_section("- A → 「1」", "- B -> 「2」", "- C → 「3」")
    assert [(e.condition, e.message) for e in spec.error_rules] == [("A", "1"), ("B", "2"), ("C", "3")]


def test_rules_and_errors_are_kept_in_memo_order_in_one_list():
    text = (
        "## 例外・エラー\n"
        "- A → 「1」\n"
        "## 処理ルール\n"
        "- 画面に表示しない\n"
        "- Bしたら成功\n"
        "## 例外・エラー\n"
        "- C → 「2」\n"
    )
    spec = parse_spec(text)

    assert spec.rules == (
        ErrorRule("A → 「1」", "A", "1"),
        DisplayRule("画面に表示しない", "画面に表示しない"),
        ConditionRule("Bしたら成功", "成功"),
        ErrorRule("C → 「2」", "C", "2"),
    )


def test_sample_rules_are_in_memo_order():
    spec = parse_spec(SAMPLE.read_text(encoding="utf-8"))

    assert [type(rule).__name__ for rule in spec.rules] == [
        "ConditionRule",
        "DisplayRule",
        "ErrorRule",
        "ErrorRule",
        "ErrorRule",
    ]

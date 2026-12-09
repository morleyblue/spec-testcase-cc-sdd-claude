"""CaseGenerator（generator.py）のテスト: 入力項目ごとのケース生成（3.1〜3.8、4.4）と、
処理ルール・例外のケース生成・必須未入力との重複統合（4.1〜4.5）、
ID の付与・要確認事項の組み立て・見出しなしの扱い（1.4、4.4、5.2、5.7、6.4）。

読み取り結果（ParsedSpec）は手で組み立てる（generator は parser に依存しない）。
"""

from dataclasses import replace

import pytest

from testcase_generator.generator import (
    ACCEPTED,
    NEEDS_CONFIRMATION,
    OTHER_ITEMS_VALID,
    generate,
)
from testcase_generator.models import (
    CaseKind,
    ConditionRule,
    Constraint,
    ConstraintKind,
    DisplayRule,
    ErrorRule,
    InputItem,
    ParsedSpec,
    PendingItem,
    PendingReason,
)

EMAIL = InputItem(
    name="メールアドレス",
    constraints=(
        Constraint(ConstraintKind.REQUIRED),
        Constraint(ConstraintKind.FORMAT, format_name="メール"),
        Constraint(ConstraintKind.MAX_LENGTH, length=100),
    ),
    source_line="メールアドレス：必須、メール形式、最大100文字",
)

PASSWORD = InputItem(
    name="パスワード",
    constraints=(
        Constraint(ConstraintKind.REQUIRED),
        Constraint(ConstraintKind.MIN_LENGTH, length=8),
        Constraint(ConstraintKind.MAX_LENGTH, length=64),
    ),
    source_line="パスワード：必須、8文字以上、最大64文字",
)

LOCK_PENDING = PendingItem(
    source_text="ロック回数は未定",
    reason=PendingReason.MARKED_UNDECIDED,
)


def _spec(*items: InputItem, pending: tuple[PendingItem, ...] = ()) -> ParsedSpec:
    return ParsedSpec(
        items=items,
        rules=(),
        pending=pending,
        missing_headings=(),
        found_any_heading=True,
        full_text="",
    )


def test_constants_match_design():
    assert ACCEPTED == "エラーにならず、入力が受け付けられる"
    assert NEEDS_CONFIRMATION == "要確認"
    assert OTHER_ITEMS_VALID == "他の入力項目には有効な値を入力する"


def test_sample_items_produce_eleven_cases_in_skeleton_order():
    result = generate(_spec(EMAIL, PASSWORD), "spec_sample.md")

    actual = [(c.case_id, c.kind, c.precondition, c.input, c.expected) for c in result.cases]
    B = CaseKind.BOUNDARY
    P = OTHER_ITEMS_VALID
    assert actual == [
        ("TC-001", CaseKind.NORMAL, P, "メールアドレス = a×44@example.com（56文字）", ACCEPTED),
        ("TC-002", CaseKind.REQUIRED_MISSING, P, "メールアドレス = 未入力（空文字）", NEEDS_CONFIRMATION),
        ("TC-003", CaseKind.FORMAT_INVALID, P, "メールアドレス = a×45example.com（@なし、56文字）", NEEDS_CONFIRMATION),
        ("TC-004", B, P, "メールアドレス = a×88@example.com（100文字）", ACCEPTED),
        ("TC-005", B, P, "メールアドレス = a×89@example.com（101文字）", NEEDS_CONFIRMATION),
        ("TC-006", CaseKind.NORMAL, P, "パスワード = a×36（36文字）", ACCEPTED),
        ("TC-007", CaseKind.REQUIRED_MISSING, P, "パスワード = 未入力（空文字）", NEEDS_CONFIRMATION),
        ("TC-008", B, P, "パスワード = a×7（7文字）", NEEDS_CONFIRMATION),
        ("TC-009", B, P, "パスワード = a×8（8文字）", ACCEPTED),
        ("TC-010", B, P, "パスワード = a×64（64文字）", ACCEPTED),
        ("TC-011", B, P, "パスワード = a×65（65文字）", NEEDS_CONFIRMATION),
    ]


def test_result_metadata_passes_through_reading_stage():
    result = generate(_spec(EMAIL, PASSWORD, pending=(LOCK_PENDING,)), "spec_sample.md")

    assert result.source_name == "spec_sample.md"
    assert result.table_available is True
    # 読み取り段階の要確認事項がそのまま先頭に来る（生成段階のものはその後ろ）。
    assert result.pending[0] == LOCK_PENDING


def test_boundary_inputs_state_the_length():
    result = generate(_spec(EMAIL, PASSWORD), "spec_sample.md")

    boundary = [c for c in result.cases if c.kind is CaseKind.BOUNDARY]
    assert len(boundary) == 6
    assert all(c.input.endswith("文字）") for c in boundary)


def test_min_length_one_skips_min_minus_one():
    item = InputItem(
        name="氏名",
        constraints=(
            Constraint(ConstraintKind.MIN_LENGTH, length=1),
            Constraint(ConstraintKind.MAX_LENGTH, length=20),
        ),
        source_line="氏名：1文字以上、最大20文字",
    )
    result = generate(_spec(item), "x.md")

    assert [(c.kind, c.input, c.expected) for c in result.cases] == [
        (CaseKind.NORMAL, "氏名 = a×10（10文字）", ACCEPTED),
        (CaseKind.BOUNDARY, "氏名 = a×1（1文字）", ACCEPTED),
        (CaseKind.BOUNDARY, "氏名 = a×20（20文字）", ACCEPTED),
        (CaseKind.BOUNDARY, "氏名 = a×21（21文字）", NEEDS_CONFIRMATION),
    ]


def test_single_item_precondition_is_dash():
    result = generate(_spec(PASSWORD), "x.md")

    assert result.cases
    assert all(c.precondition == "-" for c in result.cases)


def test_item_without_constraints_yields_only_normal_case():
    item = InputItem(name="備考", constraints=(), source_line="備考：")
    result = generate(_spec(item), "x.md")

    assert [(c.case_id, c.kind, c.precondition, c.input, c.expected) for c in result.cases] == [
        ("TC-001", CaseKind.NORMAL, "-", "備考 = a×6（6文字）", ACCEPTED),
    ]


def test_each_case_invalidates_at_most_one_item():
    # 1ケースの入力列には1項目だけを書き、他の項目は事前条件で有効値とする（3.8）。
    result = generate(_spec(EMAIL, PASSWORD), "x.md")

    for case in result.cases:
        names = [n for n in (EMAIL.name, PASSWORD.name) if case.input.startswith(f"{n} = ")]
        assert len(names) == 1
        assert case.precondition == OTHER_ITEMS_VALID


def test_equivalence_classes_have_no_dedicated_cases():
    # 同値分割（3.7）は既存ケースが代表値を兼ねる。項目ごとのケース数は規則表どおり。
    result = generate(_spec(EMAIL, PASSWORD), "x.md")

    assert sum(c.input.startswith("メールアドレス = ") for c in result.cases) == 5
    assert sum(c.input.startswith("パスワード = ") for c in result.cases) == 6


def test_no_items_yields_no_cases():
    result = generate(_spec(), "x.md")

    assert result.cases == ()
    assert result.table_available is True


def test_generation_is_deterministic():
    spec = _spec(EMAIL, PASSWORD, pending=(LOCK_PENDING,))

    assert generate(spec, "spec_sample.md") == generate(spec, "spec_sample.md")


# --- 処理ルール・例外のケース生成と、必須未入力との重複統合（4.1〜4.5） ---

SAMPLE_TEXT = """# 仕様メモ：ログイン機能

## 入力項目と制約
- メールアドレス：必須、メール形式、最大100文字
- パスワード：必須、8文字以上、最大64文字

## 処理ルール
- 登録済みのメールアドレスとパスワードが一致したらログイン成功
- パスワードは画面に表示しない

## 例外・エラー
- メールアドレス未入力 → 「メールアドレスを入力してください」
- パスワード未入力 → 「パスワードを入力してください」
- 一致するユーザーがいない → 「メールアドレスまたはパスワードが正しくありません」
- ※失敗が何回続いたらロックするかは未定（要確認にしたい例）
"""

LOGIN_RULE = ConditionRule(
    source_line="登録済みのメールアドレスとパスワードが一致したらログイン成功",
    result="ログイン成功",
)
HIDE_PASSWORD = DisplayRule(
    source_line="パスワードは画面に表示しない",
    statement="パスワードは画面に表示しない",
)
EMAIL_MISSING = ErrorRule(
    source_line="メールアドレス未入力 → 「メールアドレスを入力してください」",
    condition="メールアドレス未入力",
    message="メールアドレスを入力してください",
)
PASSWORD_MISSING = ErrorRule(
    source_line="パスワード未入力 → 「パスワードを入力してください」",
    condition="パスワード未入力",
    message="パスワードを入力してください",
)
NO_USER = ErrorRule(
    source_line="一致するユーザーがいない → 「メールアドレスまたはパスワードが正しくありません」",
    condition="一致するユーザーがいない",
    message="メールアドレスまたはパスワードが正しくありません",
)


def _full_spec(
    items: tuple[InputItem, ...],
    rules: tuple[ConditionRule | DisplayRule | ErrorRule, ...] = (),
    full_text: str = "",
) -> ParsedSpec:
    return ParsedSpec(
        items=items,
        rules=rules,
        pending=(),
        missing_headings=(),
        found_any_heading=True,
        full_text=full_text,
    )


def _sample_spec() -> ParsedSpec:
    return _full_spec(
        (EMAIL, PASSWORD),
        (LOGIN_RULE, HIDE_PASSWORD, EMAIL_MISSING, PASSWORD_MISSING, NO_USER),
        full_text=SAMPLE_TEXT,
    )


def test_sample_spec_produces_fifteen_cases_matching_skeleton():
    result = generate(_sample_spec(), "spec_sample.md")

    actual = [(c.case_id, c.kind, c.precondition, c.input, c.expected) for c in result.cases]
    B = CaseKind.BOUNDARY
    P = OTHER_ITEMS_VALID
    assert actual == [
        ("TC-001", CaseKind.NORMAL, P, "メールアドレス = a×44@example.com（56文字）", ACCEPTED),
        ("TC-002", CaseKind.REQUIRED_MISSING, P, "メールアドレス = 未入力（空文字）", "メールアドレスを入力してください"),
        ("TC-003", CaseKind.FORMAT_INVALID, P, "メールアドレス = a×45example.com（@なし、56文字）", NEEDS_CONFIRMATION),
        ("TC-004", B, P, "メールアドレス = a×88@example.com（100文字）", ACCEPTED),
        ("TC-005", B, P, "メールアドレス = a×89@example.com（101文字）", NEEDS_CONFIRMATION),
        ("TC-006", CaseKind.NORMAL, P, "パスワード = a×36（36文字）", ACCEPTED),
        ("TC-007", CaseKind.REQUIRED_MISSING, P, "パスワード = 未入力（空文字）", "パスワードを入力してください"),
        ("TC-008", B, P, "パスワード = a×7（7文字）", NEEDS_CONFIRMATION),
        ("TC-009", B, P, "パスワード = a×8（8文字）", ACCEPTED),
        ("TC-010", B, P, "パスワード = a×64（64文字）", ACCEPTED),
        ("TC-011", B, P, "パスワード = a×65（65文字）", NEEDS_CONFIRMATION),
        (
            "TC-012",
            CaseKind.RULE_SATISFIED,
            "-",
            "条件を満たす: 登録済みのメールアドレスとパスワードが一致したらログイン成功",
            "ログイン成功",
        ),
        (
            "TC-013",
            CaseKind.RULE_UNSATISFIED,
            "-",
            "条件を満たさない: 登録済みのメールアドレスとパスワードが一致したらログイン成功",
            NEEDS_CONFIRMATION,
        ),
        (
            "TC-014",
            CaseKind.DISPLAY_RULE,
            "-",
            "ルールの対象となる操作を行う: パスワードは画面に表示しない",
            "パスワードは画面に表示しない",
        ),
        (
            "TC-015",
            CaseKind.ERROR_RULE,
            "-",
            "一致するユーザーがいない",
            "メールアドレスまたはパスワードが正しくありません",
        ),
    ]


def test_sample_viewpoints_and_priorities_follow_mapping():
    result = generate(_sample_spec(), "spec_sample.md")

    rule_cases = result.cases[11:]
    assert [(c.viewpoint.value, c.priority.value) for c in rule_cases] == [
        ("正常系", "中"),
        ("異常系", "中"),
        ("正常系", "中"),
        ("異常系", "中"),
    ]
    assert result.cases[1].priority.value == "高"
    assert result.cases[6].priority.value == "高"


def test_error_message_is_used_verbatim():
    rule = ErrorRule(
        source_line="x",
        condition="サーバーが応答しない",
        message="  時間をおいて、再度お試しください｜(E-500)  ",
    )
    result = generate(_full_spec((), rules=(rule,)), "x.md")

    assert [(c.kind, c.input, c.expected) for c in result.cases] == [
        (CaseKind.ERROR_RULE, "サーバーが応答しない", "  時間をおいて、再度お試しください｜(E-500)  "),
    ]


def test_only_first_matching_error_rule_is_merged():
    first = ErrorRule("パスワード未入力 → 「A」", "パスワード未入力", "A")
    second = ErrorRule("パスワードが未入力のとき → 「B」", "パスワードが未入力のとき", "B")
    result = generate(_full_spec((PASSWORD,), rules=(first, second)), "x.md")

    missing = [c for c in result.cases if c.kind is CaseKind.REQUIRED_MISSING]
    assert [c.expected for c in missing] == ["A"]
    errors = [(c.input, c.expected) for c in result.cases if c.kind is CaseKind.ERROR_RULE]
    assert errors == [("パスワードが未入力のとき", "B")]


def test_error_for_non_required_item_is_not_merged():
    memo = InputItem(
        name="備考",
        constraints=(Constraint(ConstraintKind.MAX_LENGTH, length=10),),
        source_line="備考：最大10文字",
    )
    rule = ErrorRule("備考未入力 → 「備考を入力してください」", "備考未入力", "備考を入力してください")
    result = generate(_full_spec((memo,), rules=(rule,)), "x.md")

    assert CaseKind.REQUIRED_MISSING not in [c.kind for c in result.cases]
    assert [(c.kind, c.input, c.expected) for c in result.cases][-1] == (
        CaseKind.ERROR_RULE,
        "備考未入力",
        "備考を入力してください",
    )


def test_error_without_mitounyuu_is_not_merged():
    rule = ErrorRule("パスワード誤り → 「違います」", "パスワード誤り", "違います")
    result = generate(_full_spec((PASSWORD,), rules=(rule,)), "x.md")

    missing = [c for c in result.cases if c.kind is CaseKind.REQUIRED_MISSING]
    assert [c.expected for c in missing] == [NEEDS_CONFIRMATION]
    assert result.cases[-1].kind is CaseKind.ERROR_RULE


def test_merge_prefers_longest_matching_item_name():
    confirm = InputItem(
        name="確認用パスワード",
        constraints=(Constraint(ConstraintKind.REQUIRED),),
        source_line="確認用パスワード：必須",
    )
    confirm_missing = ErrorRule("確認用パスワード未入力 → 「C」", "確認用パスワード未入力", "C")
    password_missing = ErrorRule("パスワード未入力 → 「P」", "パスワード未入力", "P")
    spec = _full_spec((PASSWORD, confirm), rules=(confirm_missing, password_missing))
    result = generate(spec, "x.md")

    missing = {c.input: c.expected for c in result.cases if c.kind is CaseKind.REQUIRED_MISSING}
    assert missing == {"パスワード = 未入力（空文字）": "P", "確認用パスワード = 未入力（空文字）": "C"}
    assert CaseKind.ERROR_RULE not in [c.kind for c in result.cases]


def test_longest_match_on_non_required_item_is_not_merged_into_shorter_name():
    confirm = InputItem(name="確認用パスワード", constraints=(), source_line="確認用パスワード：")
    rule = ErrorRule("確認用パスワード未入力 → 「C」", "確認用パスワード未入力", "C")
    result = generate(_full_spec((PASSWORD, confirm), rules=(rule,)), "x.md")

    missing = [c.expected for c in result.cases if c.kind is CaseKind.REQUIRED_MISSING]
    assert missing == [NEEDS_CONFIRMATION]
    assert result.cases[-1].kind is CaseKind.ERROR_RULE


def test_rules_follow_memo_order_when_display_rule_comes_first():
    spec = _full_spec((), (HIDE_PASSWORD, LOGIN_RULE, NO_USER))
    result = generate(spec, "x.md")

    assert [c.kind for c in result.cases] == [
        CaseKind.DISPLAY_RULE,
        CaseKind.RULE_SATISFIED,
        CaseKind.RULE_UNSATISFIED,
        CaseKind.ERROR_RULE,
    ]


def test_errors_before_rules_keep_memo_order():
    spec = _full_spec((), (NO_USER, LOGIN_RULE))
    result = generate(spec, "x.md")

    assert [c.kind for c in result.cases] == [
        CaseKind.ERROR_RULE,
        CaseKind.RULE_SATISFIED,
        CaseKind.RULE_UNSATISFIED,
    ]


def test_rule_order_comes_from_rules_not_from_full_text():
    # 本文の見出しより前に、例外と同じ本文の行がある。順序は本文から探さず rules の並びで決まる。
    text = (
        "- 一致するユーザーがいない → 「メールアドレスまたはパスワードが正しくありません」\n"
        "## 処理ルール\n"
        "- 登録済みのメールアドレスとパスワードが一致したらログイン成功\n"
        "## 例外・エラー\n"
        "- 一致するユーザーがいない → 「メールアドレスまたはパスワードが正しくありません」\n"
    )
    spec = _full_spec((), (LOGIN_RULE, NO_USER), full_text=text)
    result = generate(spec, "x.md")

    assert [c.kind for c in result.cases] == [
        CaseKind.RULE_SATISFIED,
        CaseKind.RULE_UNSATISFIED,
        CaseKind.ERROR_RULE,
    ]


def test_full_generation_is_deterministic():
    spec = _sample_spec()

    assert generate(spec, "spec_sample.md") == generate(spec, "spec_sample.md")


# --- ID の付与、要確認事項の組み立て、見出しなしの扱い（1.4、4.4、5.2、5.7、6.4） ---


def _sample_spec_with_pending() -> ParsedSpec:
    return replace(_sample_spec(), pending=(LOCK_PENDING,))


def test_sample_pending_lists_reading_stage_then_expected_unknown_in_id_order():
    result = generate(_sample_spec_with_pending(), "spec_sample.md")

    unknown = PendingReason.EXPECTED_UNKNOWN
    assert result.pending == (
        LOCK_PENDING,
        PendingItem(EMAIL.source_line, unknown, ("TC-003",)),
        PendingItem(EMAIL.source_line, unknown, ("TC-005",)),
        PendingItem(PASSWORD.source_line, unknown, ("TC-008",)),
        PendingItem(PASSWORD.source_line, unknown, ("TC-011",)),
        PendingItem(LOGIN_RULE.source_line, unknown, ("TC-013",)),
    )


def test_every_needs_confirmation_case_has_exactly_one_pending_item():
    result = generate(_sample_spec_with_pending(), "spec_sample.md")

    unknown_ids = [c.case_id for c in result.cases if c.expected == NEEDS_CONFIRMATION]
    related = [
        case_id
        for item in result.pending
        if item.reason is PendingReason.EXPECTED_UNKNOWN
        for case_id in item.related_case_ids
    ]
    assert related == unknown_ids
    case_ids = {c.case_id for c in result.cases}
    assert all(set(item.related_case_ids) <= case_ids for item in result.pending)


def test_unmerged_required_missing_case_is_pending_with_item_line():
    result = generate(_spec(PASSWORD), "x.md")

    missing = [c for c in result.cases if c.kind is CaseKind.REQUIRED_MISSING]
    assert missing[0].expected == NEEDS_CONFIRMATION
    assert PendingItem(PASSWORD.source_line, PendingReason.EXPECTED_UNKNOWN, (missing[0].case_id,)) in result.pending


def test_no_needs_confirmation_cases_keeps_reading_stage_pending_only():
    plain = InputItem(name="氏名", constraints=(), source_line="氏名")

    result = generate(_spec(plain, pending=(LOCK_PENDING,)), "x.md")

    assert result.pending == (LOCK_PENDING,)


def _many_cases_spec(count: int) -> ParsedSpec:
    # 制約のない入力項目は正常系の1件だけになるため、項目数 = ケース数になる。
    items = tuple(InputItem(name=f"項目{i}", constraints=(), source_line=f"項目{i}") for i in range(count))
    return _spec(*items)


def test_999_cases_use_three_digit_ids():
    ids = [c.case_id for c in generate(_many_cases_spec(999), "x.md").cases]

    assert len(ids) == 999
    assert ids[0] == "TC-001"
    assert ids[-1] == "TC-999"
    assert all(len(case_id) == len("TC-001") for case_id in ids)


def test_1000_cases_widen_all_ids_to_four_digits():
    ids = [c.case_id for c in generate(_many_cases_spec(1000), "x.md").cases]

    assert len(ids) == 1000
    assert ids[0] == "TC-0001"
    assert ids[998] == "TC-0999"
    assert ids[-1] == "TC-1000"
    assert all(len(case_id) == len("TC-0001") for case_id in ids)
    assert len(set(ids)) == 1000


def test_no_headings_yields_no_table_and_single_pending_item():
    full_text = "ログイン画面のメモ\n- メールアドレス：必須\n"
    spec = ParsedSpec(
        items=(EMAIL,),
        rules=(),
        pending=(LOCK_PENDING,),
        missing_headings=("入力項目と制約", "処理ルール", "例外・エラー"),
        found_any_heading=False,
        full_text=full_text,
    )

    result = generate(spec, "memo.md")

    assert result.source_name == "memo.md"
    assert result.cases == ()
    assert result.table_available is False
    assert result.pending == (PendingItem(full_text, PendingReason.NO_HEADINGS),)


def test_generation_with_pending_is_deterministic():
    spec = _sample_spec_with_pending()

    assert generate(spec, "spec_sample.md") == generate(spec, "spec_sample.md")


# --- 制約の矛盾（2.4） ---


def _item(name: str, *constraints: Constraint) -> InputItem:
    return InputItem(name=name, constraints=constraints, source_line=f"{name}：（元の行）")


REQUIRED = Constraint(ConstraintKind.REQUIRED)
EMAIL_FORMAT = Constraint(ConstraintKind.FORMAT, format_name="メール")


def _min(length: int) -> Constraint:
    return Constraint(ConstraintKind.MIN_LENGTH, length=length)


def _max(length: int) -> Constraint:
    return Constraint(ConstraintKind.MAX_LENGTH, length=length)


CONFLICTING_CASES = {
    "最大0文字": (_max(0),),
    "0文字以上": (_min(0),),
    "最小が最大を超える": (_min(10), _max(5)),
    "最大文字数の重複": (_max(10), _max(5)),
    "最小文字数の重複": (_min(3), _min(3)),
    "形式の重複": (EMAIL_FORMAT, Constraint(ConstraintKind.FORMAT, format_name="電話番号")),
    "メール形式の最短長が最大を超える": (EMAIL_FORMAT, _max(5)),
}


@pytest.mark.parametrize("constraints", CONFLICTING_CASES.values(), ids=CONFLICTING_CASES.keys())
def test_conflicting_item_gets_only_required_missing_and_a_pending_item(constraints):
    item = _item("項目", REQUIRED, *constraints)

    result = generate(_spec(item), "x.md")

    assert [c.kind for c in result.cases] == [CaseKind.REQUIRED_MISSING]
    assert PendingItem(item.source_line, PendingReason.CONFLICTING_CONSTRAINTS) in result.pending


@pytest.mark.parametrize("constraints", CONFLICTING_CASES.values(), ids=CONFLICTING_CASES.keys())
def test_conflicting_item_without_required_gets_no_cases(constraints):
    item = _item("項目", *constraints)

    result = generate(_spec(item), "x.md")

    assert result.cases == ()
    assert result.pending == (PendingItem(item.source_line, PendingReason.CONFLICTING_CONSTRAINTS),)


@pytest.mark.parametrize(
    "constraints",
    [
        (_min(5), _max(5)),
        (EMAIL_FORMAT, _max(13)),
        (_min(1),),
        (REQUIRED, REQUIRED),
    ],
    ids=["最小と最大が同じ", "メール形式の最短長ちょうど", "最小1文字", "必須の重複"],
)
def test_non_conflicting_items_are_not_flagged(constraints):
    item = _item("項目", *constraints)

    result = generate(_spec(item), "x.md")

    assert result.cases[0].kind is CaseKind.NORMAL
    assert all(p.reason is not PendingReason.CONFLICTING_CONSTRAINTS for p in result.pending)


def test_conflicting_item_still_merges_missing_error_message():
    item = _item("ニックネーム", REQUIRED, _max(0))
    rule = ErrorRule("ニックネーム未入力 → 「入力してください」", "ニックネーム未入力", "入力してください")

    result = generate(_full_spec((item,), (rule,)), "x.md")

    assert [(c.kind, c.expected) for c in result.cases] == [(CaseKind.REQUIRED_MISSING, "入力してください")]


def test_conflicting_item_does_not_affect_other_items():
    conflicting = _item("備考", _min(10), _max(5))

    result = generate(_spec(PASSWORD, conflicting), "x.md")

    assert [c.input.split(" = ")[0] for c in result.cases] == ["パスワード"] * 6
    # 他の項目があるので、事前条件は変わらない（3.8）
    assert {c.precondition for c in result.cases} == {OTHER_ITEMS_VALID}


def test_pending_order_is_reading_then_conflicts_in_item_order_then_expected_unknown():
    first = _item("A", _max(0))
    second = _item("B", _min(10), _max(5))

    result = generate(_spec(first, PASSWORD, second, pending=(LOCK_PENDING,)), "x.md")

    reasons = [p.reason for p in result.pending]
    assert result.pending[0] == LOCK_PENDING
    assert result.pending[1:3] == (
        PendingItem(first.source_line, PendingReason.CONFLICTING_CONSTRAINTS),
        PendingItem(second.source_line, PendingReason.CONFLICTING_CONSTRAINTS),
    )
    assert set(reasons[3:]) == {PendingReason.EXPECTED_UNKNOWN}
    assert len(reasons[3:]) == 3  # パスワードの必須未入力・最小−1・最大＋1

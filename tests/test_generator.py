"""CaseGenerator（generator.py）のテスト: 入力項目ごとのケース生成（3.1〜3.8、4.4）。

読み取り結果（ParsedSpec）は手で組み立てる（generator は parser に依存しない）。
"""

from testcase_generator.generator import (
    ACCEPTED,
    NEEDS_CONFIRMATION,
    OTHER_ITEMS_VALID,
    generate,
)
from testcase_generator.models import (
    CaseKind,
    Constraint,
    ConstraintKind,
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
        condition_rules=(),
        display_rules=(),
        error_rules=(),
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
    assert result.pending == (LOCK_PENDING,)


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

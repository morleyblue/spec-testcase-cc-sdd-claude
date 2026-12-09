"""models の共有型と、ケース種別から観点・優先度への対応表のテスト（5.3〜5.6、6.3）。"""

import dataclasses

import pytest

from testcase_generator.models import (
    PRIORITY_BY_KIND,
    VIEWPOINT_BY_KIND,
    CaseKind,
    ConditionRule,
    Constraint,
    ConstraintKind,
    DisplayRule,
    ErrorRule,
    GeneratedCase,
    GenerationResult,
    InputItem,
    ParsedSpec,
    PendingItem,
    PendingReason,
    Priority,
    Viewpoint,
)

EXPECTED_TABLE = {
    CaseKind.NORMAL: (Viewpoint.NORMAL, Priority.MEDIUM),
    CaseKind.REQUIRED_MISSING: (Viewpoint.ABNORMAL, Priority.HIGH),
    CaseKind.FORMAT_INVALID: (Viewpoint.ABNORMAL, Priority.MEDIUM),
    CaseKind.BOUNDARY: (Viewpoint.BOUNDARY, Priority.HIGH),
    CaseKind.RULE_SATISFIED: (Viewpoint.NORMAL, Priority.MEDIUM),
    CaseKind.RULE_UNSATISFIED: (Viewpoint.ABNORMAL, Priority.MEDIUM),
    CaseKind.DISPLAY_RULE: (Viewpoint.NORMAL, Priority.MEDIUM),
    CaseKind.ERROR_RULE: (Viewpoint.ABNORMAL, Priority.MEDIUM),
}


def _case(kind: CaseKind) -> GeneratedCase:
    return GeneratedCase(
        case_id="TC-001", kind=kind, precondition="前提", input="入力", expected="期待"
    )


# --- 対応表（5.3〜5.6） ---


def test_case_kind_has_exactly_the_designed_members():
    assert {k.name for k in CaseKind} == {
        "NORMAL",
        "REQUIRED_MISSING",
        "FORMAT_INVALID",
        "BOUNDARY",
        "RULE_SATISFIED",
        "RULE_UNSATISFIED",
        "DISPLAY_RULE",
        "ERROR_RULE",
    }


def test_viewpoint_mapping_covers_all_case_kinds():
    assert set(VIEWPOINT_BY_KIND) == set(CaseKind)


def test_priority_mapping_covers_all_case_kinds():
    assert set(PRIORITY_BY_KIND) == set(CaseKind)


@pytest.mark.parametrize("kind", list(CaseKind))
def test_mapping_matches_design_table(kind):
    viewpoint, priority = EXPECTED_TABLE[kind]
    assert VIEWPOINT_BY_KIND[kind] is viewpoint
    assert PRIORITY_BY_KIND[kind] is priority


def test_only_required_missing_and_boundary_are_high():
    high = {k for k, p in PRIORITY_BY_KIND.items() if p is Priority.HIGH}
    assert high == {CaseKind.REQUIRED_MISSING, CaseKind.BOUNDARY}
    others = set(CaseKind) - high
    assert all(PRIORITY_BY_KIND[k] is Priority.MEDIUM for k in others)


def test_boundary_viewpoint_cases_are_high_priority():
    # 5.6: 観点が「境界値」のケースは「高」
    for kind, viewpoint in VIEWPOINT_BY_KIND.items():
        if viewpoint is Viewpoint.BOUNDARY:
            assert PRIORITY_BY_KIND[kind] is Priority.HIGH


def test_viewpoint_and_priority_labels():
    # 5.3: 観点は「正常系」「異常系」「境界値」のいずれか
    assert [v.value for v in Viewpoint] == ["正常系", "異常系", "境界値"]
    assert [p.value for p in Priority] == ["高", "中"]


@pytest.mark.parametrize("mapping", [VIEWPOINT_BY_KIND, PRIORITY_BY_KIND])
def test_mappings_are_read_only(mapping):
    with pytest.raises(TypeError):
        mapping[CaseKind.NORMAL] = None  # type: ignore[index]


# --- GeneratedCase の観点・優先度は対応表から導く（5.5） ---


@pytest.mark.parametrize("kind", list(CaseKind))
def test_generated_case_derives_viewpoint_and_priority_from_kind(kind):
    case = _case(kind)
    assert case.viewpoint is VIEWPOINT_BY_KIND[kind]
    assert case.priority is PRIORITY_BY_KIND[kind]


def test_generated_case_does_not_accept_viewpoint_or_priority():
    with pytest.raises(TypeError):
        GeneratedCase(  # type: ignore[call-arg]
            case_id="TC-001",
            kind=CaseKind.NORMAL,
            precondition="",
            input="",
            expected="",
            viewpoint=Viewpoint.BOUNDARY,
        )
    with pytest.raises(TypeError):
        GeneratedCase(  # type: ignore[call-arg]
            case_id="TC-001",
            kind=CaseKind.NORMAL,
            precondition="",
            input="",
            expected="",
            priority=Priority.HIGH,
        )


# --- 要確認事項の理由（6.3） ---


def test_pending_reason_texts():
    assert {r.name: r.value for r in PendingReason} == {
        "MARKED_UNDECIDED": "仕様メモに未定・要確認と書かれている",
        "UNRECOGNIZED_CONSTRAINT": "制約の書き方を識別できない",
        "UNRECOGNIZED_LINE": "行の書き方を読み取れない",
        "CONFLICTING_CONSTRAINTS": "制約どうしが矛盾している、または制約を満たす値を作れない",
        "EXPECTED_UNKNOWN": "期待結果（メッセージや振る舞い）が仕様メモに書かれていない",
        "NO_HEADINGS": "想定した見出しが1つもないため、仕様メモ全体を読み取れない",
    }


def test_pending_item_defaults_to_no_related_cases():
    item = PendingItem(source_text="- パスワード: TBD", reason=PendingReason.MARKED_UNDECIDED)
    assert item.related_case_ids == ()


def test_constraint_kind_labels():
    assert {k.name: k.value for k in ConstraintKind} == {
        "REQUIRED": "必須",
        "FORMAT": "形式",
        "MIN_LENGTH": "最小文字数",
        "MAX_LENGTH": "最大文字数",
    }


def test_constraint_defaults():
    c = Constraint(kind=ConstraintKind.REQUIRED)
    assert c.format_name is None
    assert c.length is None


# --- 不変性 ---


def _all_instances():
    constraint = Constraint(kind=ConstraintKind.MIN_LENGTH, length=8)
    item = InputItem(name="パスワード", constraints=(constraint,), source_line="- パスワード")
    cond = ConditionRule(source_line="- 条件", result="ログイン成功")
    disp = DisplayRule(source_line="- 表示", statement="パスワードは画面に表示しない")
    err = ErrorRule(source_line="- 例外", condition="メールアドレス未入力", message="必須です")
    pending = PendingItem(source_text="TBD", reason=PendingReason.MARKED_UNDECIDED)
    spec = ParsedSpec(
        items=(item,),
        rules=(err, cond, disp),
        pending=(pending,),
        missing_headings=(),
        found_any_heading=True,
        full_text="本文",
    )
    case = _case(CaseKind.NORMAL)
    result = GenerationResult(
        source_name="spec.md", cases=(case,), pending=(pending,), table_available=True
    )
    return [constraint, item, cond, disp, err, pending, spec, case, result]


@pytest.mark.parametrize("obj", _all_instances(), ids=lambda o: type(o).__name__)
def test_dataclasses_are_frozen(obj):
    field = dataclasses.fields(obj)[0].name
    with pytest.raises(dataclasses.FrozenInstanceError):
        setattr(obj, field, getattr(obj, field))


@pytest.mark.parametrize("obj", _all_instances(), ids=lambda o: type(o).__name__)
def test_dataclasses_are_hashable(obj):
    # コレクションが tuple なので、frozen dataclass はハッシュ可能になる
    hash(obj)


# --- 記載順のルール一覧 ---


def test_parsed_spec_kind_views_are_derived_from_rules_in_memo_order():
    cond1 = ConditionRule(source_line="Aたら1", result="1")
    cond2 = ConditionRule(source_line="Bたら2", result="2")
    disp = DisplayRule(source_line="表示しない", statement="表示しない")
    err = ErrorRule(source_line="C → 「3」", condition="C", message="3")
    spec = ParsedSpec(
        items=(),
        rules=(err, cond1, disp, cond2),
        pending=(),
        missing_headings=(),
        found_any_heading=True,
        full_text="",
    )

    assert spec.condition_rules == (cond1, cond2)
    assert spec.display_rules == (disp,)
    assert spec.error_rules == (err,)

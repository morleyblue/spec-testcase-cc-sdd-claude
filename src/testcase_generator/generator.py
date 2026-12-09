"""CaseGenerator: 読み取り結果（ParsedSpec）からテストケースと要確認事項を作る。

生成は2段階で行う。
1. ID を持たないケースの下書き（_CaseDraft）を、決定的な順序で並べる。
2. 下書きの並び順どおりに ID を一か所で付けて GeneratedCase にする。

観点・優先度は models の対応表で決まるため、ここでは CaseKind だけを指定する（5.5）。
このモジュールは models と values だけに依存し、parser には依存しない。
"""

from __future__ import annotations

from dataclasses import dataclass

from testcase_generator.models import (
    CaseKind,
    ConstraintKind,
    GeneratedCase,
    GenerationResult,
    InputItem,
    ParsedSpec,
)
from testcase_generator.values import describe_value, representative_length

ACCEPTED: str = "エラーにならず、入力が受け付けられる"
NEEDS_CONFIRMATION: str = "要確認"
OTHER_ITEMS_VALID: str = "他の入力項目には有効な値を入力する"

NO_PRECONDITION = "-"
EMPTY_VALUE = "未入力（空文字）"


@dataclass(frozen=True)
class _CaseDraft:
    """ID を付ける前のケース。"""

    kind: CaseKind
    precondition: str
    input: str
    expected: str


def generate(spec: ParsedSpec, source_name: str) -> GenerationResult:
    """同じ spec と source_name に対して常に等しい GenerationResult を返す（5.7）。"""
    # 1ケースで無効にする項目は1つだけ。他の項目がある場合は事前条件で有効値を入れる（3.8）。
    precondition = OTHER_ITEMS_VALID if len(spec.items) >= 2 else NO_PRECONDITION
    drafts: list[_CaseDraft] = []
    for item in spec.items:
        drafts.extend(_item_drafts(item, precondition))

    cases = _assign_ids(drafts)
    return GenerationResult(
        source_name=source_name,
        cases=cases,
        pending=spec.pending,
        table_available=True,
    )


def _constraint_length(item: InputItem, kind: ConstraintKind) -> int | None:
    for constraint in item.constraints:
        if constraint.kind is kind and constraint.length is not None:
            return constraint.length
    return None


def _has(item: InputItem, kind: ConstraintKind) -> bool:
    return any(constraint.kind is kind for constraint in item.constraints)


def _item_drafts(item: InputItem, precondition: str) -> list[_CaseDraft]:
    """入力項目1つ分のケースを、設計の生成規則（順1〜7）の順で作る（3.1〜3.6）。

    同値分割（3.7）は、有効クラス＝順1、未入力＝順2、形式不正＝順3、
    文字数不足＝順4、文字数超過＝順7 が代表値を兼ねるため専用のケースは作らない。
    """

    def draft(kind: CaseKind, value: str, expected: str) -> _CaseDraft:
        return _CaseDraft(kind, precondition, f"{item.name} = {value}", expected)

    def boundary(length: int, expected: str) -> _CaseDraft:
        return draft(CaseKind.BOUNDARY, describe_value(item, length), expected)

    rep = representative_length(item)
    drafts = [draft(CaseKind.NORMAL, describe_value(item, rep), ACCEPTED)]

    if _has(item, ConstraintKind.REQUIRED):
        drafts.append(draft(CaseKind.REQUIRED_MISSING, EMPTY_VALUE, NEEDS_CONFIRMATION))

    if _has(item, ConstraintKind.FORMAT):
        invalid = describe_value(item, rep, valid_format=False)
        drafts.append(draft(CaseKind.FORMAT_INVALID, invalid, NEEDS_CONFIRMATION))

    min_length = _constraint_length(item, ConstraintKind.MIN_LENGTH)
    if min_length is not None:
        # 最小−1 が 0 のときは未入力と同じ値になるため作らない。
        if min_length - 1 >= 1:
            drafts.append(boundary(min_length - 1, NEEDS_CONFIRMATION))
        drafts.append(boundary(min_length, ACCEPTED))

    max_length = _constraint_length(item, ConstraintKind.MAX_LENGTH)
    if max_length is not None:
        drafts.append(boundary(max_length, ACCEPTED))
        drafts.append(boundary(max_length + 1, NEEDS_CONFIRMATION))

    return drafts


def _assign_ids(drafts: list[_CaseDraft]) -> tuple[GeneratedCase, ...]:
    """生成順に TC-001 からの連番 ID を付ける。"""
    return tuple(
        GeneratedCase(
            case_id=f"TC-{number:03d}",
            kind=draft.kind,
            precondition=draft.precondition,
            input=draft.input,
            expected=draft.expected,
        )
        for number, draft in enumerate(drafts, start=1)
    )

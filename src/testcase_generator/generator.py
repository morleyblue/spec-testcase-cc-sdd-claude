"""CaseGenerator: 読み取り結果（ParsedSpec）からテストケースと要確認事項を作る。

生成は2段階で行う。
1. ID を持たないケースの下書き（_CaseDraft）を、決定的な順序で並べる。
2. 下書きの並び順どおりに ID を一か所で付けて GeneratedCase にし、期待結果が「要確認」のケースごとに
   要確認事項を作る（4.4、6.4）。

観点・優先度は models の対応表で決まるため、ここでは CaseKind だけを指定する（5.5）。
入力項目のケースの後に、処理ルール・例外のケースを仕様メモの記載順で並べる（4.1〜4.3）。
必須未入力と同じ条件の例外は、単独のケースにせず必須未入力ケースの期待結果にまとめる（4.5）。
制約が矛盾する入力項目は、形式・文字数のケースを作らず要確認事項に回す（2.4）。
このモジュールは models と values だけに依存し、parser には依存しない。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from testcase_generator.models import (
    CaseKind,
    ConditionRule,
    ConstraintKind,
    DisplayRule,
    ErrorRule,
    GeneratedCase,
    GenerationResult,
    InputItem,
    ParsedSpec,
    PendingItem,
    PendingReason,
    Rule,
)
from testcase_generator.values import KNOWN_FORMATS, describe_value, representative_length

ACCEPTED: str = "エラーにならず、入力が受け付けられる"
NEEDS_CONFIRMATION: str = "要確認"
OTHER_ITEMS_VALID: str = "他の入力項目には有効な値を入力する"

NO_PRECONDITION = "-"
EMPTY_VALUE = "未入力（空文字）"

# 処理ルールと例外の生成規則（4.1〜4.3）の入力列の書式。
RULE_SATISFIED_INPUT = "条件を満たす: {line}"
RULE_UNSATISFIED_INPUT = "条件を満たさない: {line}"
DISPLAY_RULE_INPUT = "ルールの対象となる操作を行う: {line}"
# 統合規則（4.5）: 例外の条件にこの語と必須項目の名前があれば、必須未入力ケースに統合する。
MISSING_KEYWORD = "未入力"

# ID の書式。1000件以上のときは全件の桁数を件数の桁数まで揃えて広げる（5.2）。
CASE_ID_PREFIX = "TC-"
MIN_ID_DIGITS = 3


@dataclass(frozen=True)
class _CaseDraft:
    """ID を付ける前のケース。"""

    kind: CaseKind
    precondition: str
    input: str
    expected: str
    source: str  # ケースの元になった仕様メモの記述（要確認事項の該当記述に使う）


def generate(spec: ParsedSpec, source_name: str) -> GenerationResult:
    """同じ spec と source_name に対して常に等しい GenerationResult を返す（5.7）。"""
    if not spec.found_any_heading:
        # 見出しが1つもない場合はケースを作らず、全文を1件の要確認事項にする（1.4）。
        return GenerationResult(
            source_name=source_name,
            cases=(),
            pending=(PendingItem(source_text=spec.full_text, reason=PendingReason.NO_HEADINGS),),
            table_available=False,
        )
    # 1ケースで無効にする項目は1つだけ。他の項目がある場合は事前条件で有効値を入れる（3.8）。
    precondition = OTHER_ITEMS_VALID if len(spec.items) >= 2 else NO_PRECONDITION
    rules = spec.rules  # 仕様メモの記載順（4.1〜4.3）
    merged = _merge_missing_errors(spec.items, rules)

    drafts: list[_CaseDraft] = []
    conflicts: list[PendingItem] = []
    for item in spec.items:
        match = merged.get(item.name)
        missing_message = match[1] if match is not None else None
        if _has_conflicting_constraints(item):
            # 制約が矛盾する項目は、形式・文字数のケースを作らず要確認事項に回す（2.4）。
            conflicts.append(PendingItem(source_text=item.source_line, reason=PendingReason.CONFLICTING_CONSTRAINTS))
            drafts.extend(_required_missing_drafts(item, precondition, missing_message))
        else:
            drafts.extend(_item_drafts(item, precondition, missing_message))
    # 処理ルールと例外のケースは入力項目のケースの後に、仕様メモの記載順で作る（4.1〜4.3）。
    merged_indices = {index for index, _ in merged.values()}
    for index, rule in enumerate(rules):
        if index not in merged_indices:
            drafts.extend(_rule_drafts(rule))

    cases = _assign_ids(drafts)
    # 要確認事項は、読み取り段階のもの（出現順）→ 制約の矛盾（項目順）→ 期待結果が不明なもの（ID 順）の順に並べる。
    return GenerationResult(
        source_name=source_name,
        cases=cases,
        pending=spec.pending + tuple(conflicts) + _expected_unknown_pending(drafts, cases),
        table_available=True,
    )


def _constraint_length(item: InputItem, kind: ConstraintKind) -> int | None:
    for constraint in item.constraints:
        if constraint.kind is kind and constraint.length is not None:
            return constraint.length
    return None


def _has(item: InputItem, kind: ConstraintKind) -> bool:
    return any(constraint.kind is kind for constraint in item.constraints)


# 1つの項目に2つ以上あると矛盾とみなす制約の種類（2.4）。
_SINGLE_CONSTRAINT_KINDS: tuple[ConstraintKind, ...] = (
    ConstraintKind.FORMAT,
    ConstraintKind.MIN_LENGTH,
    ConstraintKind.MAX_LENGTH,
)


def _has_conflicting_constraints(item: InputItem) -> bool:
    """制約が互いに矛盾する、または制約を満たす値を作れない項目かを判定する（2.4）。

    文字数 0 の制約、形式・最小・最大のいずれかの重複、最小 > 最大、既知形式の最短長 > 最大 のいずれか。
    """
    if any(sum(c.kind is kind for c in item.constraints) >= 2 for kind in _SINGLE_CONSTRAINT_KINDS):
        return True
    min_length = _constraint_length(item, ConstraintKind.MIN_LENGTH)
    max_length = _constraint_length(item, ConstraintKind.MAX_LENGTH)
    if min_length == 0 or max_length == 0:
        return True
    if max_length is None:
        return False
    if min_length is not None and min_length > max_length:
        return True
    format_spec = KNOWN_FORMATS.get(_format_name(item) or "")
    return format_spec is not None and format_spec.min_valid_length > max_length


def _format_name(item: InputItem) -> str | None:
    for constraint in item.constraints:
        if constraint.kind is ConstraintKind.FORMAT:
            return constraint.format_name
    return None


def _required_missing_drafts(item: InputItem, precondition: str, missing_message: str | None) -> list[_CaseDraft]:
    """必須未入力のケース（REQUIRED があるときだけ）。統合する例外がなければ期待結果は「要確認」（4.4、4.5）。"""
    if not _has(item, ConstraintKind.REQUIRED):
        return []
    expected = missing_message if missing_message is not None else NEEDS_CONFIRMATION
    return [_CaseDraft(CaseKind.REQUIRED_MISSING, precondition, f"{item.name} = {EMPTY_VALUE}", expected, item.source_line)]


def _merge_missing_errors(items: tuple[InputItem, ...], rules: tuple[Rule, ...]) -> Mapping[str, tuple[int, str]]:
    """統合規則（4.5）: 必須未入力ケースに統合する例外を、項目名ごとに決める（値は rules 内の位置とメッセージ）。

    - 条件が「未入力」を含む例外について、条件に含まれる項目名のうち最も長いものの項目を対象にする
      （「パスワード」と「確認用パスワード」のように名前が重なる場合に、短い名前へ誤って統合しない）。
    - 対象の項目が REQUIRED を持つときだけ統合する。1つの項目には記載順で最初の例外だけを統合し、
      残りは単独の ERROR_RULE ケースにする。
    """
    merged: dict[str, tuple[int, str]] = {}
    for index, rule in enumerate(rules):
        if not isinstance(rule, ErrorRule) or MISSING_KEYWORD not in rule.condition:
            continue
        matches = [item for item in items if item.name and item.name in rule.condition]
        if not matches:
            continue
        target = max(matches, key=lambda item: len(item.name))  # 同じ長さなら項目順で先のもの
        if _has(target, ConstraintKind.REQUIRED) and target.name not in merged:
            merged[target.name] = (index, rule.message)
    return merged


def _rule_drafts(rule: Rule) -> list[_CaseDraft]:
    """処理ルール・例外1つ分のケースを作る（4.1〜4.3）。事前条件は設けない。"""
    if isinstance(rule, ConditionRule):
        return [
            _CaseDraft(
                CaseKind.RULE_SATISFIED,
                NO_PRECONDITION,
                RULE_SATISFIED_INPUT.format(line=rule.source_line),
                rule.result,
                rule.source_line,
            ),
            _CaseDraft(
                CaseKind.RULE_UNSATISFIED,
                NO_PRECONDITION,
                RULE_UNSATISFIED_INPUT.format(line=rule.source_line),
                NEEDS_CONFIRMATION,
                rule.source_line,
            ),
        ]
    if isinstance(rule, DisplayRule):
        return [
            _CaseDraft(
                CaseKind.DISPLAY_RULE,
                NO_PRECONDITION,
                DISPLAY_RULE_INPUT.format(line=rule.source_line),
                rule.statement,
                rule.source_line,
            )
        ]
    # 期待結果は仕様メモのメッセージを一字一句そのまま使う（4.3）。
    return [_CaseDraft(CaseKind.ERROR_RULE, NO_PRECONDITION, rule.condition, rule.message, rule.source_line)]


def _item_drafts(item: InputItem, precondition: str, missing_message: str | None = None) -> list[_CaseDraft]:
    """入力項目1つ分のケースを、設計の生成規則（順1〜7）の順で作る（3.1〜3.6）。

    同値分割（3.7）は、有効クラス＝順1、未入力＝順2、形式不正＝順3、
    文字数不足＝順4、文字数超過＝順7 が代表値を兼ねるため専用のケースは作らない。
    """

    def draft(kind: CaseKind, value: str, expected: str) -> _CaseDraft:
        return _CaseDraft(kind, precondition, f"{item.name} = {value}", expected, item.source_line)

    def boundary(length: int, expected: str) -> _CaseDraft:
        return draft(CaseKind.BOUNDARY, describe_value(item, length), expected)

    rep = representative_length(item)
    drafts = [draft(CaseKind.NORMAL, describe_value(item, rep), ACCEPTED)]

    # 統合する例外があればそのメッセージを、なければ「要確認」を期待結果にする（4.4、4.5）。
    drafts.extend(_required_missing_drafts(item, precondition, missing_message))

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


def _case_ids(count: int) -> tuple[str, ...]:
    """TC-001 からの連番 ID を count 件作る。1000件以上なら全件を件数の桁数で揃える（5.2）。"""
    digits = max(MIN_ID_DIGITS, len(str(count)))
    return tuple(f"{CASE_ID_PREFIX}{number:0{digits}d}" for number in range(1, count + 1))


def _assign_ids(drafts: list[_CaseDraft]) -> tuple[GeneratedCase, ...]:
    """下書きの並び順（生成順）どおりに ID を付ける。"""
    return tuple(
        GeneratedCase(
            case_id=case_id,
            kind=draft.kind,
            precondition=draft.precondition,
            input=draft.input,
            expected=draft.expected,
        )
        for case_id, draft in zip(_case_ids(len(drafts)), drafts, strict=True)
    )


def _expected_unknown_pending(
    drafts: list[_CaseDraft], cases: tuple[GeneratedCase, ...]
) -> tuple[PendingItem, ...]:
    """期待結果が「要確認」のケースごとに、そのケース ID を関係ケースとする要確認事項を ID 順に作る（4.4、6.4）。

    該当記述は、ケースの元になった仕様メモの記述（入力項目やルールの行）にする。
    """
    return tuple(
        PendingItem(
            source_text=draft.source,
            reason=PendingReason.EXPECTED_UNKNOWN,
            related_case_ids=(case.case_id,),
        )
        for draft, case in zip(drafts, cases, strict=True)
        if case.expected == NEEDS_CONFIRMATION
    )

"""全段で共有する不変データ型と、ケース種別から観点・優先度への対応表。

観点・優先度はこのモジュールの対応表（VIEWPOINT_BY_KIND / PRIORITY_BY_KIND）だけで決める。
他のモジュールは観点・優先度を直接指定しない（5.5）。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from types import MappingProxyType


class ConstraintKind(Enum):
    REQUIRED = "必須"
    FORMAT = "形式"
    MIN_LENGTH = "最小文字数"
    MAX_LENGTH = "最大文字数"


@dataclass(frozen=True)
class Constraint:
    kind: ConstraintKind
    format_name: str | None = None  # FORMAT のとき「メール」など。それ以外は None
    length: int | None = None  # MIN_LENGTH / MAX_LENGTH のときの文字数


@dataclass(frozen=True)
class InputItem:
    name: str
    constraints: tuple[Constraint, ...]
    source_line: str  # 仕様メモの元の行（要確認事項の該当記述に使う）


@dataclass(frozen=True)
class ConditionRule:
    source_line: str
    result: str  # 条件が成立したときの結果（例: ログイン成功）


@dataclass(frozen=True)
class DisplayRule:
    source_line: str
    statement: str  # 例: パスワードは画面に表示しない


@dataclass(frozen=True)
class ErrorRule:
    source_line: str
    condition: str  # 例: メールアドレス未入力
    message: str  # 鉤括弧を除いたメッセージ本文（一字一句そのまま）


class PendingReason(Enum):
    MARKED_UNDECIDED = "仕様メモに未定・要確認と書かれている"
    UNRECOGNIZED_CONSTRAINT = "制約の書き方を識別できない"
    UNRECOGNIZED_LINE = "行の書き方を読み取れない"
    CONFLICTING_CONSTRAINTS = "制約どうしが矛盾している、または制約を満たす値を作れない"
    EXPECTED_UNKNOWN = "期待結果（メッセージや振る舞い）が仕様メモに書かれていない"
    NO_HEADINGS = "想定した見出しが1つもないため、仕様メモ全体を読み取れない"


@dataclass(frozen=True)
class PendingItem:
    source_text: str
    reason: PendingReason
    related_case_ids: tuple[str, ...] = ()


Rule = ConditionRule | DisplayRule | ErrorRule


@dataclass(frozen=True)
class ParsedSpec:
    items: tuple[InputItem, ...]
    rules: tuple[Rule, ...]  # 処理ルール・表示ルール・例外を仕様メモの記載順で保持する
    pending: tuple[PendingItem, ...]  # 読み取り段階で見つかった要確認事項
    missing_headings: tuple[str, ...]  # 見つからなかった見出し名（仕様メモ上の順）
    found_any_heading: bool
    full_text: str

    # 種類ごとの一覧は rules から導く（記載順を失わず、二重に持たないため）。
    @property
    def condition_rules(self) -> tuple[ConditionRule, ...]:
        return tuple(rule for rule in self.rules if isinstance(rule, ConditionRule))

    @property
    def display_rules(self) -> tuple[DisplayRule, ...]:
        return tuple(rule for rule in self.rules if isinstance(rule, DisplayRule))

    @property
    def error_rules(self) -> tuple[ErrorRule, ...]:
        return tuple(rule for rule in self.rules if isinstance(rule, ErrorRule))


class CaseKind(Enum):
    NORMAL = auto()
    REQUIRED_MISSING = auto()
    FORMAT_INVALID = auto()
    BOUNDARY = auto()
    RULE_SATISFIED = auto()
    RULE_UNSATISFIED = auto()
    DISPLAY_RULE = auto()
    ERROR_RULE = auto()


class Viewpoint(Enum):
    NORMAL = "正常系"
    ABNORMAL = "異常系"
    BOUNDARY = "境界値"


class Priority(Enum):
    HIGH = "高"
    MEDIUM = "中"


# 観点・優先度の対応表（5.4、5.6）。読み取り専用で公開し、他のモジュールから変更させない。
VIEWPOINT_BY_KIND: Mapping[CaseKind, Viewpoint] = MappingProxyType(
    {
        CaseKind.NORMAL: Viewpoint.NORMAL,
        CaseKind.REQUIRED_MISSING: Viewpoint.ABNORMAL,
        CaseKind.FORMAT_INVALID: Viewpoint.ABNORMAL,
        CaseKind.BOUNDARY: Viewpoint.BOUNDARY,
        CaseKind.RULE_SATISFIED: Viewpoint.NORMAL,
        CaseKind.RULE_UNSATISFIED: Viewpoint.ABNORMAL,
        CaseKind.DISPLAY_RULE: Viewpoint.NORMAL,
        CaseKind.ERROR_RULE: Viewpoint.ABNORMAL,
    }
)

PRIORITY_BY_KIND: Mapping[CaseKind, Priority] = MappingProxyType(
    {
        CaseKind.NORMAL: Priority.MEDIUM,
        CaseKind.REQUIRED_MISSING: Priority.HIGH,
        CaseKind.FORMAT_INVALID: Priority.MEDIUM,
        CaseKind.BOUNDARY: Priority.HIGH,
        CaseKind.RULE_SATISFIED: Priority.MEDIUM,
        CaseKind.RULE_UNSATISFIED: Priority.MEDIUM,
        CaseKind.DISPLAY_RULE: Priority.MEDIUM,
        CaseKind.ERROR_RULE: Priority.MEDIUM,
    }
)


@dataclass(frozen=True)
class GeneratedCase:
    case_id: str  # TC-001 形式
    kind: CaseKind
    precondition: str
    input: str
    expected: str

    @property
    def viewpoint(self) -> Viewpoint:
        return VIEWPOINT_BY_KIND[self.kind]

    @property
    def priority(self) -> Priority:
        return PRIORITY_BY_KIND[self.kind]


@dataclass(frozen=True)
class GenerationResult:
    source_name: str  # 入力ファイル名（パスではなく名前）
    cases: tuple[GeneratedCase, ...]
    pending: tuple[PendingItem, ...]
    table_available: bool  # 見出しが1つもない場合は False（1.4）

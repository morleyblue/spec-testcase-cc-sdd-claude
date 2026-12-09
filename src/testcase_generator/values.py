"""ValueFactory: 入力項目の制約と目標の文字数から、「入力」列に書く値の表記を作る（3.1、3.3〜3.6）。

- 値は `a×N` 記法（`a` を N 文字並べた値）で表し、末尾に必ず「（…N文字）」を付ける（3.6）。
- 既知の形式はメール形式のみ。既知でない形式や、N 文字ちょうどの例が作れない場合は説明文で表す。
- 乱数・日時を使わず、同じ入力には常に同じ文字列を返す。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from testcase_generator.models import ConstraintKind, InputItem

FILLER = "a"
DEFAULT_SPAN = 10  # 最大文字数がないときの上限 hi = lo + DEFAULT_SPAN


@dataclass(frozen=True)
class FormatSpec:
    """既知形式の具体例の作り方。値は「a×K + 接尾辞」で表す（K >= 1）。"""

    valid_suffix: str  # 形式を満たす値の接尾辞（例: @example.com）
    invalid_suffix: str  # 形式に合わない値の接尾辞（例: example.com）
    invalid_note: str  # 形式に合わない理由の注記（例: @なし）

    @property
    def min_valid_length(self) -> int:
        return len(FILLER) + len(self.valid_suffix)

    @property
    def min_invalid_length(self) -> int:
        return len(FILLER) + len(self.invalid_suffix)


EMAIL = FormatSpec(valid_suffix="@example.com", invalid_suffix="example.com", invalid_note="@なし")

KNOWN_FORMATS: Mapping[str, FormatSpec] = MappingProxyType({"メール": EMAIL})


def _constraint_length(item: InputItem, kind: ConstraintKind) -> int | None:
    for constraint in item.constraints:
        if constraint.kind is kind and constraint.length is not None:
            return constraint.length
    return None


def _format_name(item: InputItem) -> str | None:
    for constraint in item.constraints:
        if constraint.kind is ConstraintKind.FORMAT and constraint.format_name:
            return constraint.format_name
    return None


def representative_length(item: InputItem) -> int:
    """正常系の代表値の文字数。下限 lo と上限 hi の中央値 (lo + hi) // 2 を返す。

    lo = max(最小文字数 or 1, 既知形式の最短長)、hi = 最大文字数 or (lo + 10)。
    """
    lo = _constraint_length(item, ConstraintKind.MIN_LENGTH) or 1
    format_name = _format_name(item)
    if format_name in KNOWN_FORMATS:
        lo = max(lo, KNOWN_FORMATS[format_name].min_valid_length)
    hi = _constraint_length(item, ConstraintKind.MAX_LENGTH)
    if hi is None:
        hi = lo + DEFAULT_SPAN
    return (lo + hi) // 2


def describe_value(item: InputItem, length: int, *, valid_format: bool = True) -> str:
    """length 文字ちょうどの値の表記を返す。戻り値は必ず「（…N文字）」で終わる。

    例: describe_value(email_item, 100) -> 'a×88@example.com（100文字）'
        describe_value(password_item, 7) -> 'a×7（7文字）'
        describe_value(email_item, 56, valid_format=False) -> 'a×45example.com（@なし、56文字）'
        未知の形式: '電話番号形式を満たす値（12文字）'
    """
    if length < 1:
        raise ValueError(f"length must be >= 1: {length}")
    format_name = _format_name(item)

    if format_name is None:
        if not valid_format:
            raise ValueError(f"形式の指定がない入力項目には形式不正値を作れない: {item.name}")
        return f"{FILLER}×{length}（{length}文字）"

    spec = KNOWN_FORMATS.get(format_name)
    if valid_format:
        if spec is not None and length >= spec.min_valid_length:
            return f"{FILLER}×{length - len(spec.valid_suffix)}{spec.valid_suffix}（{length}文字）"
        return f"{format_name}形式を満たす値（{length}文字）"

    if spec is None:
        return f"{format_name}形式に合わない値（{length}文字）"
    if length >= spec.min_invalid_length:
        return f"{FILLER}×{length - len(spec.invalid_suffix)}{spec.invalid_suffix}（{spec.invalid_note}、{length}文字）"
    return f"{format_name}形式に合わない値（{spec.invalid_note}、{length}文字）"

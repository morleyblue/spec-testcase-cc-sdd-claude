"""ValueFactory（values.py）のテスト: 入力値の表記と文字数（3.1、3.3〜3.6）。"""

import re

import pytest

from testcase_generator.models import Constraint, ConstraintKind, InputItem
from testcase_generator.values import KNOWN_FORMATS, describe_value, representative_length

EMAIL = InputItem(
    name="メールアドレス",
    constraints=(
        Constraint(ConstraintKind.REQUIRED),
        Constraint(ConstraintKind.FORMAT, format_name="メール"),
        Constraint(ConstraintKind.MAX_LENGTH, length=100),
    ),
    source_line="- メールアドレス：必須、メール形式、最大100文字",
)

PASSWORD = InputItem(
    name="パスワード",
    constraints=(
        Constraint(ConstraintKind.REQUIRED),
        Constraint(ConstraintKind.MIN_LENGTH, length=8),
        Constraint(ConstraintKind.MAX_LENGTH, length=64),
    ),
    source_line="- パスワード：必須、8文字以上、最大64文字",
)

PHONE = InputItem(
    name="電話",
    constraints=(Constraint(ConstraintKind.FORMAT, format_name="電話番号"),),
    source_line="- 電話：電話番号形式",
)

PLAIN = InputItem(name="備考", constraints=(), source_line="- 備考：必須")


def _expanded_length(notation: str) -> int:
    """'a×N' 記法の本体（「（」より前）を実際の文字列に展開したときの文字数。"""
    body = notation.split("（", 1)[0]
    m = re.fullmatch(r"a×(\d+)(.*)", body)
    assert m, notation
    return int(m.group(1)) + len(m.group(2))


# --- KNOWN_FORMATS ---------------------------------------------------------


def test_known_formats_contains_only_email():
    assert set(KNOWN_FORMATS) == {"メール"}


# --- representative_length（3.1） ------------------------------------------


def test_representative_length_email_sample_is_56():
    # lo = max(1, メール最短13) = 13、hi = 100 → (13 + 100) // 2 = 56
    assert representative_length(EMAIL) == 56


def test_representative_length_password_sample_is_36():
    # lo = 8、hi = 64 → 36
    assert representative_length(PASSWORD) == 36


def test_representative_length_without_max_uses_lo_plus_10():
    item = InputItem("x", (Constraint(ConstraintKind.MIN_LENGTH, length=4),), "- x：4文字以上")
    assert representative_length(item) == (4 + 14) // 2


def test_representative_length_without_any_length_constraint():
    # lo = 1、hi = 11 → 6
    assert representative_length(PLAIN) == 6


def test_representative_length_email_without_max():
    item = InputItem("m", (Constraint(ConstraintKind.FORMAT, format_name="メール"),), "- m：メール形式")
    assert representative_length(item) == (13 + 23) // 2


def test_representative_length_unknown_format_does_not_raise_lower_bound():
    assert representative_length(PHONE) == 6


# --- describe_value: 形式なし（3.4、3.5、3.6） ------------------------------


@pytest.mark.parametrize("length", [7, 8, 36, 64, 65])
def test_password_boundary_lengths(length):
    assert describe_value(PASSWORD, length) == f"a×{length}（{length}文字）"


def test_password_sample_normal_value():
    assert describe_value(PASSWORD, 36) == "a×36（36文字）"


def test_plain_value_of_length_one():
    assert describe_value(PLAIN, 1) == "a×1（1文字）"


# --- describe_value: メール形式（3.1、3.3、3.5、3.6） -----------------------


def test_email_valid_sample_value():
    assert describe_value(EMAIL, 56) == "a×44@example.com（56文字）"


def test_email_valid_max_boundary():
    assert describe_value(EMAIL, 100) == "a×88@example.com（100文字）"


def test_email_valid_over_max_boundary():
    assert describe_value(EMAIL, 101) == "a×89@example.com（101文字）"


def test_email_invalid_format_sample_value():
    assert describe_value(EMAIL, 56, valid_format=False) == "a×45example.com（@なし、56文字）"


@pytest.mark.parametrize("length", [13, 14, 56, 100, 101])
def test_email_valid_value_has_exact_length(length):
    value = describe_value(EMAIL, length)
    assert _expanded_length(value) == length
    assert "@" in value.split("（", 1)[0]


@pytest.mark.parametrize("length", [12, 13, 56, 100])
def test_email_invalid_value_has_exact_length_and_no_at(length):
    value = describe_value(EMAIL, length, valid_format=False)
    assert _expanded_length(value) == length
    assert "@" not in value.split("（", 1)[0]


def test_email_shortest_valid_example():
    assert describe_value(EMAIL, 13) == "a×1@example.com（13文字）"


@pytest.mark.parametrize("length", [1, 7, 12])
def test_email_too_short_valid_uses_description(length):
    assert describe_value(EMAIL, length) == f"メール形式を満たす値（{length}文字）"


@pytest.mark.parametrize("length", [1, 11])
def test_email_too_short_invalid_uses_description(length):
    assert describe_value(EMAIL, length, valid_format=False) == f"メール形式に合わない値（@なし、{length}文字）"


# --- describe_value: 未知の形式 ---------------------------------------------


def test_unknown_format_valid_uses_description():
    assert describe_value(PHONE, 12) == "電話番号形式を満たす値（12文字）"


def test_unknown_format_invalid_uses_description():
    assert describe_value(PHONE, 12, valid_format=False) == "電話番号形式に合わない値（12文字）"


# --- 事後条件・事前条件・決定性 ---------------------------------------------


@pytest.mark.parametrize("item", [EMAIL, PASSWORD, PHONE, PLAIN])
@pytest.mark.parametrize("length", [1, 5, 12, 13, 56, 100, 101])
def test_every_value_ends_with_char_count(item, length):
    assert re.search(rf"（(?:[^（）]*、)?{length}文字）$", describe_value(item, length))


@pytest.mark.parametrize("item", [EMAIL, PHONE])
@pytest.mark.parametrize("length", [1, 12, 56])
def test_every_invalid_value_ends_with_char_count(item, length):
    assert re.search(rf"（(?:[^（）]*、)?{length}文字）$", describe_value(item, length, valid_format=False))


@pytest.mark.parametrize("length", [0, -1])
def test_length_below_one_is_rejected(length):
    with pytest.raises(ValueError):
        describe_value(PASSWORD, length)


def test_invalid_format_without_format_constraint_is_rejected():
    with pytest.raises(ValueError):
        describe_value(PASSWORD, 36, valid_format=False)


def test_same_input_returns_same_notation():
    first = [describe_value(EMAIL, 56), describe_value(EMAIL, 56, valid_format=False), representative_length(EMAIL)]
    second = [describe_value(EMAIL, 56), describe_value(EMAIL, 56, valid_format=False), representative_length(EMAIL)]
    assert first == second

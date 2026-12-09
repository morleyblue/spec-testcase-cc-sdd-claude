"""SpecParser: 仕様メモ本文を読み取り、ParsedSpec に振り分ける（1.1、1.3、1.4、2.1〜2.3、4.1〜4.3、6.1）。

- ファイル入出力をしない。文字列を受け取り ParsedSpec を返す純粋関数。
- 読み取りパターンはモジュール先頭の定数に集約する。
- 1行ごとの判定順: 空行は無視 → 未定マーカー（MARKED_UNDECIDED）→ 箇条書きでない行（UNRECOGNIZED_LINE）
  → セクションごとの行ハンドラ。未定マーカーの判定は行の種類の判定より必ず先に行う。
- 例外: 「入力項目と制約」の箇条書き行は、未定マーカーを制約の単位で判定する（設計の読み取り規則）。
  そのため行全体の判定を飛ばして行ハンドラに渡し、ハンドラの中で項目名・制約ごとに判定する。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from testcase_generator.models import (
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

EXPECTED_HEADINGS: tuple[str, str, str] = ("入力項目と制約", "処理ルール", "例外・エラー")
UNDECIDED_MARKERS: tuple[str, ...] = ("未定", "要確認", "TBD")  # TBD は大文字小文字を区別しない

# `#` 1〜6 個 + 空白 + 見出し名。見出し名の前後の空白は除く。
HEADING_PATTERN = re.compile(r"^#{1,6}[ \t]+(.*?)[ \t]*$")
# 行頭の `-` または `*` + 空白。グループ1が箇条書きの本文。
BULLET_PATTERN = re.compile(r"^[-*][ \t]+(.*?)[ \t]*$")

# 入力項目行: 最初の全角・半角コロンで項目名と制約列に分ける。制約は「、」または「,」で区切る。
ITEM_COLON_PATTERN = re.compile(r"[：:]")
CONSTRAINT_SEPARATOR_PATTERN = re.compile(r"[、,]")
# 制約の識別（前後の空白を除いた制約の記述全体と一致させる）。
REQUIRED_PATTERN = re.compile(r"必須")
FORMAT_PATTERN = re.compile(r"(.+)形式")
MIN_LENGTH_PATTERN = re.compile(r"(\d+)文字以上")
MAX_LENGTH_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"最大(\d+)文字"),
    re.compile(r"(\d+)文字(?:以下|以内)"),
)
# 制約単位の要確認事項の該当記述: 「項目名：制約の記述」
PENDING_CONSTRAINT_TEXT = "{name}：{constraint}"

# 処理ルール行: 「表示」を含めば表示ルール。そうでなく接続語を含めば条件と結果のルール。
DISPLAY_KEYWORD = "表示"
RULE_CONJUNCTIONS: tuple[str, ...] = ("たら", "れば", "場合は", "場合", "ときは", "とき")
# 条件と結果のルールの結果の前に付く区切り（読点・空白）を除く。
RULE_RESULT_LEADING_CHARS = "、,，。 \t\u3000"
# 例外行: 最初の矢印（`→` または `->`）で条件とメッセージに分ける。
ERROR_ARROW_PATTERN = re.compile(r"→|->")
MESSAGE_OPEN_BRACKET = "「"
MESSAGE_CLOSE_BRACKET = "」"


@dataclass
class _Accumulator:
    """読み取り中の結果を出現順にためる。セクションの行ハンドラはここに追加する。"""

    items: list[InputItem] = field(default_factory=list)
    condition_rules: list[ConditionRule] = field(default_factory=list)
    display_rules: list[DisplayRule] = field(default_factory=list)
    error_rules: list[ErrorRule] = field(default_factory=list)
    pending: list[PendingItem] = field(default_factory=list)

    def add_pending(self, source_text: str, reason: PendingReason) -> None:
        self.pending.append(PendingItem(source_text=source_text, reason=reason))


# セクションの行ハンドラ: 箇条書き行の本文を受け取り、結果に振り分ける。
# 未定マーカーを含む行は渡されない（_PER_PART_UNDECIDED_SECTIONS のセクションを除く。そこではハンドラが判定する）。
SectionLineHandler = Callable[[str, _Accumulator], None]


def _parse_constraint(text: str) -> Constraint | None:
    """制約の記述を識別する。識別できなければ None。"""
    if REQUIRED_PATTERN.fullmatch(text):
        return Constraint(ConstraintKind.REQUIRED)
    if match := MIN_LENGTH_PATTERN.fullmatch(text):
        return Constraint(ConstraintKind.MIN_LENGTH, length=int(match.group(1)))
    for pattern in MAX_LENGTH_PATTERNS:
        if match := pattern.fullmatch(text):
            return Constraint(ConstraintKind.MAX_LENGTH, length=int(match.group(1)))
    if match := FORMAT_PATTERN.fullmatch(text):
        return Constraint(ConstraintKind.FORMAT, format_name=match.group(1).strip())
    return None


def _read_item_line(content: str, acc: _Accumulator) -> None:
    """入力項目行「項目名：制約、制約」を読み取る（2.1、2.2、2.3、6.1）。

    - コロンがない行: 未定マーカーを含めば MARKED_UNDECIDED、含まなければ UNRECOGNIZED_LINE。
    - 項目名が未定マーカーを含む行: 項目そのものが未確定のため、行全体を MARKED_UNDECIDED にする。
    - 項目名が空、または制約の記述が1つもない行（例: 「氏名：」「氏名：、 ,」）: UNRECOGNIZED_LINE。
    - 制約ごとに: 未定マーカー → MARKED_UNDECIDED、識別できない → UNRECOGNIZED_CONSTRAINT
      （該当記述は「項目名：制約」）。同じ行の他の制約は有効なまま残す。
    - 識別できた制約が1つもなくても InputItem にする（2.1: 行ごとに1つの入力項目。3.1 の正常系の元になる）。
      未定・識別できない制約は要確認事項に回すだけで、制約としては持たない。
    """
    parts = ITEM_COLON_PATTERN.split(content, maxsplit=1)
    if len(parts) < 2:
        reason = PendingReason.MARKED_UNDECIDED if contains_undecided_marker(content) else PendingReason.UNRECOGNIZED_LINE
        acc.add_pending(content, reason)
        return
    name = parts[0].strip()
    if contains_undecided_marker(name):
        acc.add_pending(content, PendingReason.MARKED_UNDECIDED)
        return
    texts = [t.strip() for t in CONSTRAINT_SEPARATOR_PATTERN.split(parts[1]) if t.strip()]
    if not name or not texts:  # 「：必須」や「氏名：」は項目として読み取れない
        acc.add_pending(content, PendingReason.UNRECOGNIZED_LINE)
        return

    constraints: list[Constraint] = []
    for text in texts:
        pending_text = PENDING_CONSTRAINT_TEXT.format(name=name, constraint=text)
        if contains_undecided_marker(text):
            acc.add_pending(pending_text, PendingReason.MARKED_UNDECIDED)
            continue
        constraint = _parse_constraint(text)
        if constraint is None:
            acc.add_pending(pending_text, PendingReason.UNRECOGNIZED_CONSTRAINT)
            continue
        constraints.append(constraint)
    acc.items.append(InputItem(name=name, constraints=tuple(constraints), source_line=content))


def _find_first_conjunction(content: str) -> tuple[int, str] | None:
    """行内で最初に現れる接続語の位置と接続語。同じ位置なら長いもの（「場合は」＞「場合」）を選ぶ。"""
    found = [(content.find(c), c) for c in RULE_CONJUNCTIONS if c in content]
    if not found:
        return None
    return min(found, key=lambda pos_conj: (pos_conj[0], -len(pos_conj[1])))


def _read_rule_line(content: str, acc: _Accumulator) -> None:
    """処理ルール行を読み取る（4.1、4.2）。

    - 「表示」を含む → DisplayRule（statement は行の本文そのまま）。接続語より優先する。
    - 接続語を含む → ConditionRule。最初に現れた接続語より後ろ（先頭の読点・空白を除く）を result にする。
    - どちらでもない、または条件（接続語より前）か結果が空 → UNRECOGNIZED_LINE。
    """
    if DISPLAY_KEYWORD in content:
        acc.display_rules.append(DisplayRule(source_line=content, statement=content))
        return
    first = _find_first_conjunction(content)
    if first is not None:
        position, conjunction = first
        condition = content[:position].strip()
        result = content[position + len(conjunction) :].lstrip(RULE_RESULT_LEADING_CHARS).strip()
        if condition and result:
            acc.condition_rules.append(ConditionRule(source_line=content, result=result))
            return
    acc.add_pending(content, PendingReason.UNRECOGNIZED_LINE)


def _strip_message_brackets(message: str) -> str:
    """前後の鉤括弧の1組だけを除く。両側にそろっていなければそのまま返す（4.3: 一字一句そのまま）。"""
    if len(message) >= 2 and message.startswith(MESSAGE_OPEN_BRACKET) and message.endswith(MESSAGE_CLOSE_BRACKET):
        return message[len(MESSAGE_OPEN_BRACKET) : -len(MESSAGE_CLOSE_BRACKET)]
    return message


def _read_error_line(content: str, acc: _Accumulator) -> None:
    """例外行「条件 → 「メッセージ」」を読み取る（4.3）。

    - 最初の矢印で条件とメッセージに分け、それぞれ前後の空白を除く。メッセージは前後の「」の1組だけを除く。
    - 矢印がない、または条件・メッセージが空 → UNRECOGNIZED_LINE。
    """
    match = ERROR_ARROW_PATTERN.search(content)
    if match is not None:
        condition = content[: match.start()].strip()
        message = _strip_message_brackets(content[match.end() :].strip())
        if condition and message:
            acc.error_rules.append(ErrorRule(source_line=content, condition=condition, message=message))
            return
    acc.add_pending(content, PendingReason.UNRECOGNIZED_LINE)


# 見出し名 → 行ハンドラ。
_SECTION_HANDLERS: Mapping[str, SectionLineHandler] = MappingProxyType(
    {
        "入力項目と制約": _read_item_line,
        "処理ルール": _read_rule_line,
        "例外・エラー": _read_error_line,
    }
)

# 未定マーカーを行全体ではなく行ハンドラの中で（制約の単位で）判定するセクション。
_PER_PART_UNDECIDED_SECTIONS: frozenset[str] = frozenset({"入力項目と制約"})


def contains_undecided_marker(text: str) -> bool:
    """`UNDECIDED_MARKERS` のいずれかを含むか。TBD は大文字小文字を区別しない。"""
    for marker in UNDECIDED_MARKERS:
        if marker == "TBD":
            if marker.casefold() in text.casefold():
                return True
        elif marker in text:
            return True
    return False


def _match_heading(line: str) -> str | None:
    match = HEADING_PATTERN.match(line)
    return match.group(1) if match else None


def parse_spec(text: str) -> ParsedSpec:
    acc = _Accumulator()
    found: set[str] = set()
    current: str | None = None  # 想定見出しのセクション内なら見出し名。想定外の見出しや見出し前は None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        heading = _match_heading(line)
        if heading is not None:
            current = heading if heading in EXPECTED_HEADINGS else None
            if current is not None:
                found.add(current)
            continue
        if current is None or not line:
            continue
        _read_section_line(line, current, acc)

    found_any_heading = bool(found)
    return ParsedSpec(
        items=tuple(acc.items),
        condition_rules=tuple(acc.condition_rules),
        display_rules=tuple(acc.display_rules),
        error_rules=tuple(acc.error_rules),
        pending=tuple(acc.pending),  # 見出しがなければセクション行がないため常に空
        missing_headings=tuple(h for h in EXPECTED_HEADINGS if h not in found),
        found_any_heading=found_any_heading,
        full_text=text,
    )


def _read_section_line(line: str, section: str, acc: _Accumulator) -> None:
    bullet = BULLET_PATTERN.match(line)
    content = bullet.group(1) if bullet else line
    if bullet is not None and section in _PER_PART_UNDECIDED_SECTIONS:
        _SECTION_HANDLERS[section](content, acc)
        return
    if contains_undecided_marker(content):
        acc.add_pending(content, PendingReason.MARKED_UNDECIDED)
        return
    if bullet is None:
        acc.add_pending(content, PendingReason.UNRECOGNIZED_LINE)
        return
    _SECTION_HANDLERS[section](content, acc)

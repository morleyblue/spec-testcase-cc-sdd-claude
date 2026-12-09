"""SpecParser: 仕様メモ本文を読み取り、ParsedSpec に振り分ける（1.1、1.3、1.4、6.1）。

- ファイル入出力をしない。文字列を受け取り ParsedSpec を返す純粋関数。
- 読み取りパターンはモジュール先頭の定数に集約する。
- 1行ごとの判定順: 空行は無視 → 未定マーカー（MARKED_UNDECIDED）→ 箇条書きでない行（UNRECOGNIZED_LINE）
  → セクションごとの行ハンドラ。未定マーカーの判定は行の種類の判定より必ず先に行う。
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from testcase_generator.models import (
    ConditionRule,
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


# セクションの行ハンドラ: 未定マーカーを含まない箇条書き行の本文を受け取り、結果に振り分ける。
SectionLineHandler = Callable[[str, _Accumulator], None]


def _ignore_line(content: str, acc: _Accumulator) -> None:
    """行の種類ごとの読み取りがまだないセクション用。ケースの元も要確認事項も作らない。"""


# 見出し名 → 行ハンドラ。入力項目行・制約（3.2）、処理ルール行・例外行（3.3）で差し替える。
_SECTION_HANDLERS: Mapping[str, SectionLineHandler] = MappingProxyType(
    {
        "入力項目と制約": _ignore_line,
        "処理ルール": _ignore_line,
        "例外・エラー": _ignore_line,
    }
)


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
    if contains_undecided_marker(content):
        acc.add_pending(content, PendingReason.MARKED_UNDECIDED)
        return
    if bullet is None:
        acc.add_pending(content, PendingReason.UNRECOGNIZED_LINE)
        return
    _SECTION_HANDLERS[section](content, acc)

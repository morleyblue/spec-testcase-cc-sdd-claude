# Design Document

## Overview
**Purpose**: testcase-generator は、テスト設計を担当する SE / PL に、仕様メモ（Markdown）からテストケース表の下書きを自動生成する機能を提供する。境界値や異常系の観点を機械的に洗い出し、手作業での抜けをなくす。

**Users**: SE / PL がターミナルから仕様メモのファイルを指定して実行し、出力された Markdown のテストケース表をレビューする。

**Impact**: グリーンフィールドの新規 CLI ツールである。既存システムへの変更はない。

### Goals
- 所定の見出し構成の仕様メモから、正常系・異常系・境界値のテストケース表を決定的に生成する
- 期待結果を推測で埋めず、未定・記載なしの箇所を要確認事項として一覧化する
- 同じ入力からは常にバイト単位で同一の出力を得られるようにし、Git での差分レビューを可能にする

### Non-Goals
- 組み合わせテスト、非機能（セキュリティ・性能）観点のケース生成
- Markdown 以外の出力形式（CSV、Excel）、Web 画面
- 自由記述の仕様メモの解釈、LLM による生成
- テストの実行、仕様メモの自動修正

## Boundary Commitments

### This Spec Owns
- 仕様メモの読み取り規則（見出し、入力項目行、制約、処理ルール行、例外行、未定マーカーの認識）
- テストケースの生成規則（どの制約から、どの種類のケースを、どの順序で作るか）
- ケース種別から観点・優先度への対応表
- 出力ファイル（テストケース表と要確認事項）の書式
- CLI の引数、終了コード、エラー・警告メッセージ

### Out of Boundary
- 仕様メモの作成・修正（書き手の責任。ツールは入力ファイルを変更しない）
- 生成されたケースの妥当性の最終判断（利用者のレビューの責任）
- 出力されたテストケース表の後続利用（テスト管理ツールへの取り込み、実行）
- 組み合わせ・非機能観点、Markdown 以外の出力形式、Web 画面

### Allowed Dependencies
- Python 3.11 以上の標準ライブラリ（argparse、pathlib、re、dataclasses、enum、sys）
- 開発・テスト用: pytest
- 上記以外の実行時依存（外部ライブラリ、ネットワーク、LLM API）を追加してはならない

### Revalidation Triggers
- 仕様メモの見出し名・行書式の認識規則の変更（既存の仕様メモが読めなくなる可能性）
- 出力表の列構成、観点名、優先度の対応表の変更（後続でこの表を使う利用者に影響）
- ケースの生成順序・ID 付与規則の変更（再生成時に差分が出る）
- CLI の引数・終了コードの変更

## Architecture

### Architecture Pattern & Boundary Map
入出力を CLI 層に閉じ込め、内部は純粋関数のパイプライン（解析 → 生成 → 描画）とする。各段はファイルや標準出力に触れない。

```mermaid
graph LR
    User --> Cli
    Cli --> SpecParser
    SpecParser --> CaseGenerator
    CaseGenerator --> ValueFactory
    CaseGenerator --> MarkdownRenderer
    MarkdownRenderer --> Cli
    Cli --> OutputFile
```

**Architecture Integration**:
- Selected pattern: パイプライン。各段が不変データを受け取り不変データを返すため、決定性（5.7）と単体テストのしやすさを両立する。
- Domain/feature boundaries: 読み取り規則は `parser`、生成規則は `generator`、値の具体化は `values`、書式は `renderer`、入出力は `cli` だけが持つ。
- New components rationale: 下記 Components and Interfaces を参照。
- Steering compliance: ステアリング未整備のため、本設計の決定を基準とする。

**Dependency Direction**（左のモジュールだけを import できる。逆方向は違反とする）:
`models` → `values` → `parser` / `generator` → `renderer` → `cli`
- `parser` と `generator` は互いに import しない（`models` の型だけを共有する）。
- `renderer` は `models` だけを import する。

### Technology Stack

| Layer | Choice / Version | Role in Feature | Notes |
|-------|------------------|-----------------|-------|
| CLI | Python 3.11+ / argparse | 引数解析、終了コード | 標準ライブラリ |
| Core | Python 3.11+ / re, dataclasses, enum | 解析・生成・描画 | 型ヒント必須、`frozen=True` の dataclass |
| Packaging | pyproject.toml / setuptools | `testcase-generator` コマンドの提供 | `[project.scripts]` |
| Test | pytest 8 系 | 単体・結合・ゴールデンテスト | 開発用依存のみ |

## File Structure Plan

### Directory Structure
```
pyproject.toml                          # パッケージ定義、CLI エントリポイント、pytest 設定
src/testcase_generator/
├── __init__.py                         # パッケージマーカー（公開 API なし）
├── __main__.py                         # python -m testcase_generator 用。cli.main を呼ぶだけ
├── models.py                           # 全段で共有する型（dataclass、Enum）と観点・優先度の対応表
├── values.py                           # ValueFactory: 制約から入力値の表記を作る
├── parser.py                           # SpecParser: 仕様メモ本文 → ParsedSpec
├── generator.py                        # CaseGenerator: ParsedSpec → GenerationResult
├── renderer.py                         # MarkdownRenderer: GenerationResult → Markdown 文字列
└── cli.py                              # Cli: 引数、ファイル入出力、警告・エラー表示、終了コード
tests/
├── test_models.py                      # 観点・優先度の対応表
├── test_values.py                      # 入力値の表記と文字数
├── test_parser.py                      # 読み取り規則、要確認事項への振り分け
├── test_generator.py                   # 生成規則、重複統合、順序、ID
├── test_renderer.py                    # 表の列、冒頭、要確認事項、エスケープ
├── test_cli.py                         # ファイルなし、上書き防止、入力不変、終了コード
├── test_golden.py                      # サンプルに対する出力の完全一致と再実行の同一性
└── fixtures/
    └── spec_sample_testcases.md        # examples/spec_sample.md の期待出力（レビュー済みのもの）
```

### Modified Files
- `README.md` — 使い方（インストール、実行例、仕様メモの書き方）の節を追加する

## System Flows

```mermaid
flowchart TD
    Start --> ReadFile
    ReadFile -->|読めない| ErrNotFound
    ReadFile --> Parse
    Parse --> HasHeadings
    HasHeadings -->|見出しが1つもない| WholeTextPending
    HasHeadings -->|一部欠けている| WarnMissing
    HasHeadings -->|すべてある| Generate
    WarnMissing --> Generate
    Generate --> Render
    WholeTextPending --> Render
    Render --> CheckOutput
    CheckOutput -->|既存かつ上書き指定なし| ErrExists
    CheckOutput --> WriteFile
    WriteFile -->|書き込めない| ErrWrite
```

- 出力先の存在確認は書き込み直前に行い、書き込みは排他作成（`x` モード）とする。`--force` 指定時のみ上書きする（5.9）。
- 見出しが1つもない場合は表を描画せず、仕様メモ全文を要確認事項1件として出力する（1.4）。終了コードは 0 とし、標準エラーに警告を出す。

## Requirements Traceability

| Requirement | Summary | Components | Interfaces | Flows |
|-------------|---------|------------|------------|-------|
| 1.1 | 3見出しの読み取り | SpecParser | `parse_spec` | Parse |
| 1.2 | ファイルなし・読めない | Cli | `main` | ErrNotFound |
| 1.3 | 一部見出し欠落の警告 | SpecParser, Cli | `ParsedSpec.missing_headings` | WarnMissing |
| 1.4 | 見出しなし → 全文を要確認 | SpecParser, CaseGenerator, MarkdownRenderer | `PendingReason.NO_HEADINGS` | WholeTextPending |
| 1.5 | 入力ファイルを変更しない | Cli | `main`（読み取り専用で開く、出力先と同一パスを拒否） | WriteFile |
| 2.1 | 「項目名：制約」行の読み取り | SpecParser | `InputItem` | Parse |
| 2.2 | 4種類の制約の識別 | SpecParser | `ConstraintKind` | Parse |
| 2.3 | 識別できない制約 → 要確認 | SpecParser | `PendingReason.UNRECOGNIZED_CONSTRAINT` | Parse |
| 2.4 | 矛盾した制約 → 要確認、形式・文字数のケースを作らない | CaseGenerator | `PendingReason.CONFLICTING_CONSTRAINTS` | Generate |
| 3.1 | 正常系ケース | CaseGenerator, ValueFactory | `CaseKind.NORMAL` | Generate |
| 3.2 | 必須未入力ケース | CaseGenerator | `CaseKind.REQUIRED_MISSING` | Generate |
| 3.3 | 形式不正ケース | CaseGenerator, ValueFactory | `CaseKind.FORMAT_INVALID` | Generate |
| 3.4 | 最小−1、最小 | CaseGenerator, ValueFactory | `CaseKind.BOUNDARY` | Generate |
| 3.5 | 最大、最大＋1 | CaseGenerator, ValueFactory | `CaseKind.BOUNDARY` | Generate |
| 3.6 | 境界値の文字数明記 | ValueFactory | `describe_value` | Generate |
| 3.7 | 同値クラスごとの代表値 | CaseGenerator | 同値クラスと既存ケースの対応（下記） | Generate |
| 3.8 | 1ケース1無効項目 | CaseGenerator | 事前条件「他の入力項目には有効な値」 | Generate |
| 4.1 | 処理ルールの成立・不成立 | SpecParser, CaseGenerator | `CaseKind.RULE_SATISFIED`, `RULE_UNSATISFIED` | Generate |
| 4.2 | 表示ルールの確認 | SpecParser, CaseGenerator | `CaseKind.DISPLAY_RULE` | Generate |
| 4.3 | 例外のメッセージを一字一句 | SpecParser, CaseGenerator | `ErrorRule.message` | Generate |
| 4.4 | 記載なし → 期待結果「要確認」 | CaseGenerator | `PendingReason.EXPECTED_UNKNOWN` | Generate |
| 4.5 | 必須と例外の重複統合 | CaseGenerator | 統合規則（下記） | Generate |
| 5.1 | 6列の Markdown 表 | MarkdownRenderer, Cli | `render` | Render |
| 5.2 | 連番 ID | CaseGenerator | `GeneratedCase.case_id` | Generate |
| 5.3 | 観点は3分類 | models | `Viewpoint` | Generate |
| 5.4 | 境界値・異常系・正常系の分類 | models | `VIEWPOINT_BY_KIND` | Generate |
| 5.5 | 優先度は種類だけで決定 | models | `PRIORITY_BY_KIND` | Generate |
| 5.6 | 高・中の規則 | models | `PRIORITY_BY_KIND` | Generate |
| 5.7 | 再実行で同一出力 | CaseGenerator, MarkdownRenderer | 決定的な順序、日時を出力しない | Generate, Render |
| 5.8 | 冒頭の記載事項 | MarkdownRenderer | `render` | Render |
| 5.9 | 既存ファイルを上書きしない | Cli | `--force` | ErrExists |
| 5.10 | 書き込めない → エラー、作りかけを残さない | Cli | `main` | ErrWrite |
| 6.1 | 未定マーカー → 要確認、推測しない | SpecParser | `PendingReason.MARKED_UNDECIDED` | Parse |
| 6.2 | 最下部に要確認一覧 | MarkdownRenderer | `render` | Render |
| 6.3 | 該当記述と理由 | models, MarkdownRenderer | `PendingItem` | Render |
| 6.4 | 関係するケース ID | CaseGenerator | `PendingItem.related_case_ids` | Generate |
| 6.5 | 0件なら「要確認事項なし」 | MarkdownRenderer | `render` | Render |

## Components and Interfaces

| Component | Layer | Intent | Req Coverage | Key Dependencies | Contracts |
|-----------|-------|--------|--------------|------------------|-----------|
| models | Types | 共有型と観点・優先度の対応表 | 5.3, 5.4, 5.5, 5.6, 6.3 | なし | State |
| ValueFactory | Core | 制約から入力値の表記を作る | 3.1, 3.3, 3.4, 3.5, 3.6 | models (P0) | Service |
| SpecParser | Core | 仕様メモ本文の読み取り | 1.1, 1.3, 1.4, 2.1, 2.2, 2.3, 4.1, 4.2, 4.3, 6.1 | models (P0) | Service |
| CaseGenerator | Core | ケース生成、重複統合、順序と ID | 1.4, 2.4, 3.1〜3.8, 4.1〜4.5, 5.2, 5.7, 6.4 | models (P0), ValueFactory (P0) | Service |
| MarkdownRenderer | Core | 出力 Markdown の書式 | 1.4, 5.1, 5.7, 5.8, 6.2, 6.3, 6.5 | models (P0) | Service |
| Cli | Runtime | 引数、入出力、警告、終了コード | 1.2, 1.3, 1.5, 5.1, 5.9, 5.10 | 全コンポーネント (P0) | Service |

### Types

#### models

| Field | Detail |
|-------|--------|
| Intent | 全段で共有する不変データ型と、ケース種別から観点・優先度への対応表を定義する |
| Requirements | 5.3, 5.4, 5.5, 5.6, 6.3 |

**Responsibilities & Constraints**
- すべての dataclass は `frozen=True`。コレクションは `tuple` を使う（決定性と不変性のため）。
- 処理ルールと例外の記載順は `ParsedSpec.rules` の並びだけで表す。種類ごとの一覧は `rules` から導くプロパティとし、別に保持しない（記載順の情報を失わず、二重に持たないため）。
- 観点・優先度はこのモジュールの対応表だけで決める。他のモジュールは観点・優先度を直接指定してはならない（5.5）。

**Contracts**: State [x]

```python
class ConstraintKind(Enum):
    REQUIRED = "必須"
    FORMAT = "形式"
    MIN_LENGTH = "最小文字数"
    MAX_LENGTH = "最大文字数"

@dataclass(frozen=True)
class Constraint:
    kind: ConstraintKind
    format_name: str | None = None   # FORMAT のとき「メール」など。それ以外は None
    length: int | None = None        # MIN_LENGTH / MAX_LENGTH のときの文字数

@dataclass(frozen=True)
class InputItem:
    name: str
    constraints: tuple[Constraint, ...]
    source_line: str                 # 仕様メモの元の行（要確認事項の該当記述に使う）

@dataclass(frozen=True)
class ConditionRule:
    source_line: str
    result: str                      # 条件が成立したときの結果（例: ログイン成功）

@dataclass(frozen=True)
class DisplayRule:
    source_line: str
    statement: str                   # 例: パスワードは画面に表示しない

@dataclass(frozen=True)
class ErrorRule:
    source_line: str
    condition: str                   # 例: メールアドレス未入力
    message: str                     # 鉤括弧を除いたメッセージ本文（一字一句そのまま）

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
    rules: tuple[Rule, ...]                   # 処理ルール・表示ルール・例外を仕様メモの記載順で保持する
    pending: tuple[PendingItem, ...]          # 読み取り段階で見つかった要確認事項
    missing_headings: tuple[str, ...]         # 見つからなかった見出し名（仕様メモ上の順）
    found_any_heading: bool
    full_text: str
    @property
    def condition_rules(self) -> tuple[ConditionRule, ...]: ...   # rules から ConditionRule だけを記載順で取り出す
    @property
    def display_rules(self) -> tuple[DisplayRule, ...]: ...       # 同上（DisplayRule）
    @property
    def error_rules(self) -> tuple[ErrorRule, ...]: ...           # 同上（ErrorRule）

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

VIEWPOINT_BY_KIND: Mapping[CaseKind, Viewpoint]   # 下表
PRIORITY_BY_KIND: Mapping[CaseKind, Priority]     # 下表

@dataclass(frozen=True)
class GeneratedCase:
    case_id: str                     # TC-001 形式
    kind: CaseKind
    precondition: str
    input: str
    expected: str
    @property
    def viewpoint(self) -> Viewpoint: ...   # VIEWPOINT_BY_KIND[self.kind]
    @property
    def priority(self) -> Priority: ...     # PRIORITY_BY_KIND[self.kind]

@dataclass(frozen=True)
class GenerationResult:
    source_name: str                 # 入力ファイル名（パスではなく名前）
    cases: tuple[GeneratedCase, ...]
    pending: tuple[PendingItem, ...]
    table_available: bool            # 見出しが1つもない場合は False（1.4）
```

**観点・優先度の対応表**（5.4、5.6）

| CaseKind | 観点 | 優先度 |
|----------|------|--------|
| NORMAL | 正常系 | 中 |
| REQUIRED_MISSING | 異常系 | 高 |
| FORMAT_INVALID | 異常系 | 中 |
| BOUNDARY（最小−1、最小、最大、最大＋1 のすべて） | 境界値 | 高 |
| RULE_SATISFIED | 正常系 | 中 |
| RULE_UNSATISFIED | 異常系 | 中 |
| DISPLAY_RULE | 正常系 | 中 |
| ERROR_RULE | 異常系 | 中 |

- 対応表はすべての `CaseKind` を網羅しなければならない（`test_models.py` で検証する）。

### Core

#### ValueFactory（`values.py`）

| Field | Detail |
|-------|--------|
| Intent | 入力項目の制約と目標の文字数から、テストケースの「入力」列に書く値の表記を作る |
| Requirements | 3.1, 3.3, 3.4, 3.5, 3.6 |

**Responsibilities & Constraints**
- 値は `a×N` 記法で表す（`a` を N 文字並べた値）。長い文字列を表に直接書かないため。
- 生成するすべての表記に、末尾の「（N文字）」で文字数を明記する（3.6）。
- 既知の形式はメール形式のみ。既知でない形式は具体例を作らず、説明文で表す。
- 同じ入力に対して常に同じ文字列を返す（乱数・日時を使わない）。

**Contracts**: Service [x]

```python
KNOWN_FORMATS: Mapping[str, FormatSpec]   # 現時点では {"メール": EMAIL}

def representative_length(item: InputItem) -> int:
    """正常系の代表値の文字数。下限 lo と上限 hi の中央値 (lo + hi) // 2 を返す。
    lo = max(最小文字数 or 1, 既知形式の最短長)、hi = 最大文字数 or (lo + 10)。"""

def describe_value(item: InputItem, length: int, *, valid_format: bool = True) -> str:
    """例: describe_value(email_item, 100) -> 'a×88@example.com（100文字）'
          describe_value(password_item, 7) -> 'a×7（7文字）'
          describe_value(email_item, 56, valid_format=False) -> 'a×45example.com（@なし、56文字）'
          未知の形式: '電話番号形式を満たす値（12文字）'"""
```
- Preconditions: `length >= 1`。呼び出し側（CaseGenerator）は、2.4 に該当する項目（文字数 0 の制約を含む）について呼び出さないことでこれを保証する。
- Postconditions: 戻り値は必ず「（…N文字）」で終わる。既知形式で N 文字ちょうどの例が作れない場合（例: メール形式で N < 13）は、説明文「メール形式を満たす値（N文字）」を返す。

#### SpecParser（`parser.py`）

| Field | Detail |
|-------|--------|
| Intent | 仕様メモ本文を読み取り、入力項目・処理ルール・例外・要確認事項に振り分ける |
| Requirements | 1.1, 1.3, 1.4, 2.1, 2.2, 2.3, 4.1, 4.2, 4.3, 6.1 |

**Responsibilities & Constraints**
- ファイル入出力をしない。文字列を受け取り `ParsedSpec` を返す純粋関数。
- 読み取りパターンはモジュール先頭の定数に集約する。

**Contracts**: Service [x]

```python
EXPECTED_HEADINGS: tuple[str, str, str] = ("入力項目と制約", "処理ルール", "例外・エラー")
UNDECIDED_MARKERS: tuple[str, ...] = ("未定", "要確認", "TBD")   # TBD は大文字小文字を区別しない
RULE_CONJUNCTIONS: tuple[str, ...] = ("たら", "れば", "場合は", "場合", "ときは", "とき")

def parse_spec(text: str) -> ParsedSpec: ...
```

**読み取り規則**
| 対象 | 規則 | 読み取れないとき |
|------|------|------------------|
| 見出し | `#` 1〜6 個 + 空白 + 見出し名。前後の空白を除いて `EXPECTED_HEADINGS` と完全一致したものをセクション開始とし、次の見出しまでをその本文とする | 一致しない見出しの本文は無視する |
| 箇条書き行 | 行頭の `-` または `*` + 空白。空行は無視 | 箇条書きでない非空行は `UNRECOGNIZED_LINE` |
| 未定マーカー | 行（入力項目行では制約の単位）に `UNDECIDED_MARKERS` を含む | その行・制約からはケースを作らず `MARKED_UNDECIDED`（6.1） |
| 入力項目行 | `項目名` + `：` または `:` + 制約列。制約は `、` または `,` で区切る | コロンがなければ `UNRECOGNIZED_LINE` |
| 制約 | `必須` → REQUIRED、`(.+)形式` → FORMAT、`(\d+)文字以上` → MIN_LENGTH、`最大(\d+)文字` または `(\d+)文字(以下\|以内)` → MAX_LENGTH | `UNRECOGNIZED_CONSTRAINT`（2.3）。同じ行の他の制約は有効 |
| 処理ルール行 | 「表示」を含む → DisplayRule。そうでなく `RULE_CONJUNCTIONS` のいずれかを含む → ConditionRule（最初に現れた接続語より後ろを `result` とする） | `UNRECOGNIZED_LINE` |
| 例外行 | `→` または `->` で条件とメッセージに分ける。メッセージの前後の `「」` だけを除く | `UNRECOGNIZED_LINE` |

- 処理ルール行と例外行は、読み取った順に `rules` に入れる。仕様メモのセクションの並びが入れ替わっていても、仕様メモの上からの順になる。
- 制約どうしの矛盾は判定しない（2.4 は CaseGenerator が判定する）。読み取り段階では個々の制約が識別できるかだけを見る。
- 見出しが1つも見つからない場合: `found_any_heading=False`、`pending` は空、`full_text` に全文を保持する（1.4 の要確認事項は CaseGenerator が作る）。
- `missing_headings` には見つからなかった見出し名を `EXPECTED_HEADINGS` の順で入れる（1.3）。

#### CaseGenerator（`generator.py`）

| Field | Detail |
|-------|--------|
| Intent | `ParsedSpec` からテストケースと要確認事項を作り、決定的な順序で ID を付ける |
| Requirements | 1.4, 3.1〜3.8, 4.1〜4.5, 5.2, 5.7, 6.4 |

**Contracts**: Service [x]

```python
ACCEPTED: str = "エラーにならず、入力が受け付けられる"
NEEDS_CONFIRMATION: str = "要確認"
OTHER_ITEMS_VALID: str = "他の入力項目には有効な値を入力する"

def generate(spec: ParsedSpec, source_name: str) -> GenerationResult: ...
```
- Postconditions: 同じ `spec` と `source_name` に対して常に等しい `GenerationResult` を返す（5.7）。

**制約の矛盾（2.4）**: 次のいずれかに当たる入力項目は「制約が矛盾する項目」とする。
- MIN_LENGTH または MAX_LENGTH の文字数が 0
- FORMAT、MIN_LENGTH、MAX_LENGTH のいずれかが同じ項目に2つ以上ある
- 最小文字数 > 最大文字数
- 既知形式の最短長（例: メール形式は13文字）> 最大文字数

制約が矛盾する項目では、下表の順1・3〜7 を作らず、順2（REQUIRED があるとき）だけを作る。あわせて、その項目の `source_line` を該当記述とする `CONFLICTING_CONSTRAINTS` の PendingItem（関係するケースなし）を1件作る。

**入力項目ごとの生成規則**（仕様メモの項目順に、各項目について上から順に生成する）
| 順 | 条件 | CaseKind | 入力 | 期待結果 |
|----|------|----------|------|----------|
| 1 | 常に | NORMAL | 代表長の有効値 | `ACCEPTED` |
| 2 | REQUIRED あり | REQUIRED_MISSING | 「未入力（空文字）」 | 統合規則を参照。統合しない場合は `要確認` |
| 3 | FORMAT あり | FORMAT_INVALID | 代表長の形式不正値 | `要確認` |
| 4 | MIN_LENGTH あり、かつ 最小−1 ≥ 1 | BOUNDARY | 最小−1 文字の値 | `要確認` |
| 5 | MIN_LENGTH あり | BOUNDARY | 最小文字数の値 | `ACCEPTED` |
| 6 | MAX_LENGTH あり | BOUNDARY | 最大文字数の値 | `ACCEPTED` |
| 7 | MAX_LENGTH あり | BOUNDARY | 最大＋1 文字の値 | `要確認` |

- 事前条件: 入力項目が2つ以上あれば `OTHER_ITEMS_VALID`、1つなら `-`（3.8）。
- 最小−1 が 0 になる場合（最小1文字）は、未入力と同じ値になるため 4 を作らない。
- 入力列は `項目名 = 値の表記` とする。
- **同値分割（3.7）**: 有効クラス＝順1、無効クラス「未入力」＝順2、「形式不正」＝順3、「文字数不足」＝順4、「文字数超過」＝順7 を代表値とし、専用のケースは作らない。

**処理ルールと例外の生成規則**（入力項目のケースの後に、`ParsedSpec.rules` の順＝仕様メモの記載順で生成する。本文から順序を探し直さない）
| 対象 | CaseKind | 入力 | 期待結果 |
|------|----------|------|----------|
| ConditionRule | RULE_SATISFIED | 「条件を満たす: 〈元の行〉」 | `result` |
| ConditionRule | RULE_UNSATISFIED | 「条件を満たさない: 〈元の行〉」 | `要確認` |
| DisplayRule | DISPLAY_RULE | 「ルールの対象となる操作を行う: 〈元の行〉」 | `statement` |
| ErrorRule（統合されなかったもの） | ERROR_RULE | `condition` | `message`（4.3） |

**統合規則（4.5）**
- ErrorRule の `condition` が、REQUIRED を持つ入力項目の `name` を含み、かつ「未入力」を含む場合、その ErrorRule は単独のケースにせず、その項目の REQUIRED_MISSING ケースの期待結果を `message` にする。
- 1つの項目に該当する ErrorRule が複数あるときは、仕様メモで先に書かれたものを使い、残りは単独の ERROR_RULE ケースにする。

**ID と要確認事項**
- ID は生成順に `TC-001` から振る。1000件以上になる場合は桁数を全件で揃えて広げる（5.2）。
- 期待結果が `要確認` のケースごとに `EXPECTED_UNKNOWN` の PendingItem を作り、`related_case_ids` にそのケースの ID を入れる（4.4、6.4）。
- 要確認事項の順序: 読み取り段階のもの（仕様メモの出現順） → 制約の矛盾（項目順） → 期待結果が不明なもの（ID 順）。
- `found_any_heading=False` のとき: ケースは0件、`table_available=False`、要確認事項は `full_text` を該当記述とする `NO_HEADINGS` の1件だけ（1.4）。

#### MarkdownRenderer（`renderer.py`）

| Field | Detail |
|-------|--------|
| Intent | `GenerationResult` を出力 Markdown 文字列に変換する |
| Requirements | 1.4, 5.1, 5.7, 5.8, 6.2, 6.3, 6.5 |

**Contracts**: Service [x]

```python
def render(result: GenerationResult) -> str: ...
```

**出力書式**
```markdown
# テストケース表（下書き）: 〈source_name〉

> この表は testcase-generator が生成した下書きです。人間のレビューを前提としています。
> 入力値の `a×N` は、a を N 文字並べた値を表します。

- 入力: 〈source_name〉
- ケース数: 正常系 N件 / 異常系 N件 / 境界値 N件（合計 N件）

## テストケース

| ID | 観点 | 事前条件 | 入力 | 期待結果 | 優先度 |
|----|------|----------|------|----------|--------|
| TC-001 | 正常系 | … | … | … | 中 |

## 要確認事項

| No | 該当する記述 | 確認が必要な理由 | 関係するケース |
|----|--------------|------------------|----------------|
| 1 | … | … | TC-003 |
```
- `table_available=False` のときは「## テストケース」節に「想定した見出しが見つからないため、テストケースを生成していません。」とだけ書き、表を出さない（1.4）。
- 要確認事項が0件のときは、表の代わりに「要確認事項なし」と書く（6.5）。
- 関係するケースがないときは `-` と書く。
- セル内の `|` は `\|` に、改行は `<br>` に置き換える。
- 生成日時・実行環境などの可変情報を含めない。末尾は改行1つで終える（5.7）。

### Runtime

#### Cli（`cli.py`）

| Field | Detail |
|-------|--------|
| Intent | コマンドライン引数の解析、ファイルの読み書き、警告・エラー表示、終了コード |
| Requirements | 1.2, 1.3, 1.5, 5.1, 5.9 |

**Contracts**: Service [x]

```python
def main(argv: Sequence[str] | None = None) -> int: ...
```

**コマンド仕様**
```
testcase-generator SPEC_FILE [-o OUTPUT] [--force]
```
- `OUTPUT` の既定値: 入力と同じディレクトリの `〈入力ファイル名の拡張子なし〉_testcases.md`。
- 入力は UTF-8（BOM 付き可）として読み取り専用で開く。

| 状況 | 標準エラーへの表示 | 終了コード |
|------|---------------------|------------|
| 正常終了 | `出力しました: 〈出力パス〉`（標準出力） | 0 |
| 見出しの一部が欠落 | `警告: 見出し「〈名前〉」が見つかりません`（欠落ごとに1行） | 0 |
| 見出しが1つもない | `警告: 想定した見出しが見つからないため、全文を要確認事項として出力しました` | 0 |
| 入力ファイルがない・読めない・UTF-8 でない | `エラー: 仕様メモを読み込めません: 〈ファイル名〉（〈理由〉）` | 1 |
| 出力先が既に存在し `--force` なし | `エラー: 出力先が既に存在します: 〈パス〉。上書きする場合は --force を指定してください` | 1 |
| 出力先が入力ファイルと同じ | `エラー: 出力先に入力ファイルは指定できません` | 1 |
| 出力ファイルを書き込めない（フォルダがない、権限がないなど） | `エラー: 出力先に書き込めません: 〈パス〉（〈理由〉）` | 1 |
| 引数の誤り | argparse の既定メッセージ | 2 |

- エラー時は出力ファイルを作らない（1.2）。書き込みの途中で失敗した場合は、作りかけの出力ファイルを削除する（5.10）。

## Error Handling

### Error Strategy
- 入力ファイルと出力先の問題は、CLI 層で早期に検出して終了コード 1 で止める（Fail Fast）。
- 仕様メモの内容の問題（見出し欠落、読み取れない行、未定事項、矛盾した制約）はエラーにしない。読み取れた範囲で生成を続け、要確認事項と警告で知らせる（Graceful Degradation）。生成結果を最大限残しつつ、穴を利用者に見せるためである。

### Monitoring
- CLI ツールのため、ログ基盤は持たない。警告・エラーは標準エラーに出す。

## Testing Strategy

### Unit Tests
- `test_models.py`: `VIEWPOINT_BY_KIND` と `PRIORITY_BY_KIND` がすべての `CaseKind` を網羅し、必須未入力と境界値だけが「高」であること（5.4〜5.6）。
- `test_values.py`: `describe_value` が指定文字数ちょうどの値を表し、必ず文字数を明記すること。メール形式の有効値・形式不正値、短すぎて例を作れない場合の説明文（3.3〜3.6）。
- `test_parser.py`: サンプルの3見出し・2項目・制約4種類の読み取り（1.1、2.1、2.2）。処理ルールと例外が記載順で `rules` に入ること。識別できない制約、矢印のない例外行、未定マーカーが要確認事項に振り分けられ、ケースの元にならないこと（2.3、6.1）。見出しの一部欠落と全欠落（1.3、1.4）。
- `test_generator.py`: 最小1文字のとき最小−1を作らないこと、境界値の4ケース（3.4、3.5）。必須と例外の重複統合（4.5）。1ケース1無効項目の事前条件（3.8）。期待結果「要確認」と要確認事項の ID の対応（4.4、6.4）。制約が矛盾する4つの場合のそれぞれで、形式・文字数のケースを作らず要確認事項を作り、必須未入力のケースは残ること（2.4）。見出しより前に同じ本文の行があっても、ルールと例外の順序が変わらないこと。
- `test_renderer.py`: 6列の見出し行、冒頭の記載事項、`|` のエスケープ、要確認事項なしの表示、見出しなしのときに表を出さないこと（5.1、5.8、6.2、6.5、1.4）。

### Integration Tests
- `test_cli.py`: 存在しないファイルでエラー終了し出力ファイルを作らないこと（1.2）。既存の出力先を `--force` なしで上書きしないこと、`--force` で上書きすること（5.9）。実行前後で入力ファイルのバイト列が変わらないこと、出力先に入力と同じパスを指定すると拒否すること（1.5）。見出し欠落時の警告が標準エラーに出ること（1.3）。出力先のフォルダがないときに、出力先と理由を含むエラーで終了コード 1 になり、トレースバックを出さず、ファイルを作らないこと（5.10）。矛盾した制約を含む仕様メモでも終了コード 0 で出力されること（2.4）。

### E2E / Golden Tests
- `test_golden.py`: `examples/spec_sample.md` の出力が `tests/fixtures/spec_sample_testcases.md` と完全一致すること。同じ入力で2回実行した出力が完全一致すること（5.7）。期待出力はユーザーのレビューを経て確定する。

**サンプルに対する期待出力の骨子**（`examples/spec_sample.md`）
| ID | 観点 | 入力（要旨） | 期待結果 | 優先度 |
|----|------|--------------|----------|--------|
| TC-001 | 正常系 | メールアドレス = a×44@example.com（56文字） | エラーにならず、入力が受け付けられる | 中 |
| TC-002 | 異常系 | メールアドレス = 未入力 | メールアドレスを入力してください | 高 |
| TC-003 | 異常系 | メールアドレス = @なしの値（56文字） | 要確認 | 中 |
| TC-004 | 境界値 | メールアドレス = 100文字 | エラーにならず、入力が受け付けられる | 高 |
| TC-005 | 境界値 | メールアドレス = 101文字 | 要確認 | 高 |
| TC-006 | 正常系 | パスワード = a×36（36文字） | エラーにならず、入力が受け付けられる | 中 |
| TC-007 | 異常系 | パスワード = 未入力 | パスワードを入力してください | 高 |
| TC-008〜011 | 境界値 | パスワード = 7 / 8 / 64 / 65文字 | 要確認 / 受け付け / 受け付け / 要確認 | 高 |
| TC-012 | 正常系 | ログイン条件を満たす | ログイン成功 | 中 |
| TC-013 | 異常系 | ログイン条件を満たさない | 要確認 | 中 |
| TC-014 | 正常系 | パスワード表示ルール | パスワードは画面に表示しない | 中 |
| TC-015 | 異常系 | 一致するユーザーがいない | メールアドレスまたはパスワードが正しくありません | 中 |

要確認事項: ロック回数の未定（関係ケースなし）、TC-003・005・008・011・013 の期待結果。

## Open Questions / Risks
- **処理ルール不成立と例外の重なり**: TC-013（ログイン条件を満たさない）と TC-015（一致するユーザーがいない）は実質的に同じ確認になる。両者を自動で結びつける規則は文章の意味理解が必要なため本設計では扱わず、レビューで統合する前提とする。頻出する場合は、要件の追加を検討する。
- **表記ゆれ**: 「100文字まで」「8桁以上」など、認識パターン外の書き方は要確認事項に回る。パターンの追加は Revalidation Trigger に該当する。

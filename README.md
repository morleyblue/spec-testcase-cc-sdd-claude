# spec-testcase-cc-sdd-claude

[Claude Code](https://claude.com/claude-code) で **Kiro 流の仕様駆動開発（Spec-Driven Development, SDD）** を試すためのサンドボックスリポジトリです。[cc-sdd](https://github.com/gotalab/cc-sdd) の `kiro-*` スキルを使います。

入っているのは SDD 用のツール一式（Claude Code のスキルと Kiro のテンプレート）と、このワークフローで作った CLI ツール [testcase-generator](#testcase-generator) です。機能は **要件 → 設計 → タスク → 実装** の順に、フェーズごとの承認を経て仕様化され、その後に実装されます。

## testcase-generator

仕様メモ（Markdown）から、テストケース表の下書きを Markdown で生成する CLI です。仕様は [.kiro/specs/testcase-generator/](.kiro/specs/testcase-generator/) にあります。

生成される表は、人がレビューする前提の下書きです。仕様メモに書かれていない期待結果は推測で埋めずに「要確認」とし、ファイルの最下部に要確認事項として一覧にします。

### インストール

Python 3.11 以上が必要です。実行時に使うのは標準ライブラリだけです。

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"    # テストを実行しない場合は pip install -e . で足ります
```

テストは `python -m pytest -q` で実行します。

### 実行例

```bash
# サンプルの仕様メモから生成する（出力先: examples/spec_sample_testcases.md）
testcase-generator examples/spec_sample.md

# 出力先を指定する
testcase-generator examples/spec_sample.md -o /tmp/login_testcases.md

# 出力先が既にあるときに上書きする
testcase-generator examples/spec_sample.md --force
```

- 出力先を指定しないときは、入力と同じ場所に `〈入力名〉_testcases.md` を作ります。
- 出力先が既にあるときは、`--force` を付けない限り上書きせず、エラー（終了コード 1）で止まります。
- 出力先に入力ファイル自身は指定できません。入力ファイルは変更しません。
- `python -m testcase_generator` でも同じように起動できます。

生成結果の例は [tests/fixtures/spec_sample_testcases.md](tests/fixtures/spec_sample_testcases.md) にあります。

### 仕様メモの書き方

[examples/spec_sample.md](examples/spec_sample.md) と同じ形で書きます。ファイルは UTF-8 で保存します（BOM 付きでも読めます）。

```markdown
## 入力項目と制約
- メールアドレス：必須、メール形式、最大100文字
- パスワード：必須、8文字以上、最大64文字

## 処理ルール
- 登録済みのメールアドレスとパスワードが一致したらログイン成功
- パスワードは画面に表示しない

## 例外・エラー
- メールアドレス未入力 → 「メールアドレスを入力してください」
```

- **見出し**: 「入力項目と制約」「処理ルール」「例外・エラー」の3つを使います。`#` の数は問いません。それ以外の見出しの下に書いた内容は読み飛ばします。
- **行の書き方**: 各セクションの中身は `-` または `*` で始まる箇条書きにします。箇条書きでない行は要確認事項になります。
- **入力項目と制約**: `項目名：制約1、制約2` の形で書きます。コロンは全角・半角のどちらでもよく、区切りは `、` でも `,` でも構いません。認識する制約は次の4種類です。
  - `必須`
  - `〇〇形式`（例: `メール形式`）
  - `N文字以上`
  - `最大N文字`、`N文字以下`、`N文字以内`

  これ以外の書き方（例: `100文字まで`）は要確認事項になります。
  また、制約どうしが矛盾する項目（例: `10文字以上、最大5文字`、`最大0文字`、`メール形式、最大5文字`）は、必須未入力のケースだけを作り、残りは要確認事項に回します。
- **処理ルール**: 「表示」を含む行は表示ルールとして扱い、その確認ケースを作ります。「たら」「れば」「場合」「とき」を含む行は条件と結果のルールとして扱い、条件を満たす場合と満たさない場合のケースを作ります。
- **例外・エラー**: `条件 → 「メッセージ」` の形で書きます。矢印は `->` でも構いません。メッセージは一字一句そのまま期待結果になります。`〇〇未入力` の形の例外は、その項目の「必須」のケースにまとめます。
- **未定マーカー**: 「未定」「要確認」「TBD」を含む行（入力項目の行では制約）からはケースを作らず、要確認事項に載せます。

## ディレクトリ構成

```
.
├── CLAUDE.md                     # Claude Code が読み込むプロジェクト指示
├── .claude/
│   └── skills/kiro-*/SKILL.md    # SDD ワークフローのスキル（/kiro-* で呼び出す）
└── .kiro/
    ├── settings/templates/       # 仕様書・ステアリング文書のテンプレート
    │   ├── specs/                # requirements, design, tasks, research, init.json
    │   ├── steering/             # product, tech, structure
    │   └── steering-custom/      # api-standards, testing, security など
    ├── steering/                 # （/kiro-steering で作成）プロジェクト全体の文脈
    └── specs/<feature>/          # （/kiro-spec-init で作成）機能ごとのフォルダ
```

- **ステアリング**（`.kiro/steering/`）: どの仕様からも参照される、プロジェクト全体のルールと文脈です。プロダクトの目的、技術スタック、コード構成などを置きます。
- **仕様**（`.kiro/specs/<feature>/`）: 1つの機能についての文書一式です。`spec.json`、`requirements.md`、`design.md`、`tasks.md` と、必要に応じて `brief.md`、`research.md` が入ります。

## 前提条件

- Claude Code（CLI、VS Code 拡張、デスクトップ版、Web 版のいずれか）をリポジトリのルートで開いていること。ルートで開くと `CLAUDE.md` と `.claude/skills/` が読み込まれます。

## クイックスタート

```text
# 1. （任意）プロジェクトの記憶を初期化する
/kiro-steering

# 2. アイデアを計画にする（brief.md を作成。規模が大きければ roadmap.md も作成）
/kiro-discovery "タグと期限を扱える CLI の ToDo アプリ"

# 3. フェーズごとにレビューしながら仕様を作る
/kiro-spec-init "タグと期限を扱える CLI の ToDo アプリ"
/kiro-spec-requirements todo-cli
/kiro-spec-design todo-cli
/kiro-spec-tasks todo-cli

# 4. 実装する
/kiro-impl todo-cli

# 進捗はいつでも確認できる
/kiro-spec-status todo-cli
```

3つのフェーズをまとめて生成するときは `/kiro-spec-quick "説明"` を使います。`--auto` を付けると、途中で確認のために止まりません。

## ワークフロー

| フェーズ | コマンド | 出力 |
|---|---|---|
| 0. ステアリング（任意） | `/kiro-steering`, `/kiro-steering-custom` | `.kiro/steering/*.md` |
| ディスカバリー | `/kiro-discovery "アイデア"` | `brief.md`（複数仕様にまたがる場合は `roadmap.md` も） |
| 1a. 初期化 | `/kiro-spec-init "説明"` | `.kiro/specs/<feature>/spec.json` |
| 1b. 要件 | `/kiro-spec-requirements <feature>` | `requirements.md`（EARS 形式） |
| ギャップ分析（任意） | `/kiro-validate-gap <feature>` | 要件と既存コードの差分の分析 |
| 1c. 設計 | `/kiro-spec-design <feature> [-y]` | `design.md`, `research.md` |
| 設計レビュー（任意） | `/kiro-validate-design <feature>` | 対話形式の設計レビュー |
| 1d. タスク | `/kiro-spec-tasks <feature> [-y] [--sequential]` | `tasks.md` |
| 2. 実装 | `/kiro-impl <feature> [tasks] [--review required\|inline\|off]` | コードとテスト（TDD） |
| 最終チェック | `/kiro-validate-impl <feature>` | タスク間の統合の検証 |

関連する機能が複数あるときは、まず `/kiro-discovery` で `roadmap.md` を作ります。そのあと `/kiro-spec-batch` を実行すると、依存関係の順（ウェーブ単位）にすべての仕様が並列で作成されます。

### 承認ゲート

各フェーズの状態は `spec.json` の `approvals.{requirements,design,tasks}` に記録されます。次のフェーズに進む前に、人がレビューして承認する前提です。`-y` フラグを付けると承認を省略して先に進めるので、意図して早く進めたいときだけ使ってください。

### 実装モード

- `/kiro-impl <feature>`: **自律モード**。未完了のタスクごとにサブエージェントが実装し、独立したレビューを受けます。最後に全体の検証が行われます。
- `/kiro-impl <feature> 1.1,1.2`: **手動モード**。指定したタスクだけをメインのコンテキストで実行します。このモードでも各タスクはレビューを通過する必要があります。
- `--review off`: タスクごとのレビューを省略します。使った場合も、最後に `/kiro-validate-impl` を必ず実行してください。

### 補助スキル

他のスキルから呼び出されるスキルです。直接実行することはほとんどありません。

- `kiro-review`: 仕様とタスクの範囲に照らして、タスクごとに批判的にレビューします。
- `kiro-debug`: 実装や検証が失敗したときに、根本原因から調査します。
- `kiro-verify-completion`: 「完了した」と判断する前に、テストの実行結果などの新しい証拠を求めます。

## 言語設定

仕様書は、各機能の `spec.json` にある `"language"` で指定した言語で書かれます。テンプレートの既定値は **日本語（`ja`）** です。英語にしたいときは、`/kiro-spec-init` を実行する前に `.kiro/settings/templates/specs/init.json` を書き換えるか、作成後に `spec.json` を編集してください。

## カスタマイズ

- 生成される文書の構成を変えたいときは、`.kiro/settings/templates/` のテンプレートを編集します。
- API 規約、テスト、セキュリティなどのドメイン固有ルールは `/kiro-steering-custom` で追加します。追加したルールは `.kiro/steering/` に保存されます。
- プロジェクト全体のエージェント向け指示は [CLAUDE.md](CLAUDE.md) にあります。

"""コマンドラインの入口。

現時点の ``main`` はパッケージの土台（タスク 1.1）用の仮実装で、何もせず
終了コード 0 を返す。引数解析・ファイル入出力・終了コードの本実装は
タスク 6.1 でこの関数を置き換えて行う。
"""

from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """コマンドを実行し、終了コードを返す（仮実装: 常に 0）。"""
    return 0

"""パッケージの土台（タスク 1.1）の確認テスト。"""

import importlib
import inspect
import subprocess
import sys


def test_package_is_importable() -> None:
    module = importlib.import_module("testcase_generator")
    assert module.__name__ == "testcase_generator"


def test_cli_main_is_entry_point_returning_exit_code() -> None:
    from testcase_generator import cli

    params = inspect.signature(cli.main).parameters
    assert list(params) == ["argv"]
    assert params["argv"].default is None


def test_python_dash_m_runs_cli_main() -> None:
    # 引数なしでは cli.main の引数解析が SPEC_FILE の不足で終了コード 2 を返す。
    # 同じ結果になることで、python -m が cli.main に処理を渡していることを確かめる。
    result = subprocess.run(
        [sys.executable, "-m", "testcase_generator"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "usage: testcase-generator" in result.stderr
    assert "SPEC_FILE" in result.stderr

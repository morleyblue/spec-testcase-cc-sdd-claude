"""サンプルの仕様メモに対するゴールデンテスト（5.7、5.8）。

期待出力 `tests/fixtures/spec_sample_testcases.md` は、生成結果を写したものではなく、
設計書の「サンプルに対する期待出力の骨子」と出力書式から手で書き起こしたもの。
"""

from pathlib import Path

from testcase_generator.cli import main

ROOT = Path(__file__).resolve().parent.parent
SAMPLE = ROOT / "examples" / "spec_sample.md"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "spec_sample_testcases.md"


def _run_cli(work_dir: Path) -> bytes:
    """サンプルの写しに対して CLI を実行し、出力ファイルのバイト列を返す。"""
    work_dir.mkdir()
    spec = work_dir / "spec_sample.md"
    spec.write_bytes(SAMPLE.read_bytes())

    code = main([str(spec)])

    assert code == 0
    return (work_dir / "spec_sample_testcases.md").read_bytes()


def test_sample_output_matches_fixture_byte_for_byte(tmp_path: Path) -> None:
    actual = _run_cli(tmp_path / "run")

    assert actual == FIXTURE.read_bytes()


def test_sample_output_is_identical_across_runs(tmp_path: Path) -> None:
    first = _run_cli(tmp_path / "first")
    second = _run_cli(tmp_path / "second")

    assert first == second

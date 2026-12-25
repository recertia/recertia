"""iter_complete_lines drops a trailing torn JSONL record, including a torn-only file."""

from __future__ import annotations

from pathlib import Path

from recertia.fsutil.jsonl import iter_complete_lines


def test_iter_complete_lines_yields_newline_terminated_records(tmp_path: Path) -> None:
    path = tmp_path / "ok.jsonl"
    path.write_bytes(b'{"a":1}\n{"b":2}\n')
    assert list(iter_complete_lines(path)) == [b'{"a":1}', b'{"b":2}']


def test_iter_complete_lines_drops_trailing_partial_after_complete(tmp_path: Path) -> None:
    path = tmp_path / "torn-tail.jsonl"
    path.write_bytes(b'{"a":1}\n{"b":2')
    assert list(iter_complete_lines(path)) == [b'{"a":1}']


def test_iter_complete_lines_drops_file_that_is_only_a_partial_line(tmp_path: Path) -> None:
    path = tmp_path / "torn-only.jsonl"
    path.write_bytes(b'{"a":1')
    assert list(iter_complete_lines(path)) == []


def test_iter_complete_lines_missing_and_empty_are_empty(tmp_path: Path) -> None:
    assert list(iter_complete_lines(tmp_path / "missing.jsonl")) == []
    empty = tmp_path / "empty.jsonl"
    empty.write_bytes(b"")
    assert list(iter_complete_lines(empty)) == []

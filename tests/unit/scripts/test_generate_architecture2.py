"""Pure helpers in scripts/generate_architecture2.py (fence split + link rewrite)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts.generate_architecture2 import (
    chapter_id,
    first_heading,
    iter_fenced_segments,
    rewrite_links,
)

REPO = Path(__file__).resolve().parents[3]
SCRIPT = REPO / "scripts" / "generate_architecture2.py"


def test_chapter_id_is_stable_and_drops_md_suffix() -> None:
    assert chapter_id("architecture/overview.md") == "ch-architecture-overview"
    assert chapter_id("adr/0001-graph-with-loops.md") == "ch-adr-0001-graph-with-loops"


def test_first_heading_uses_the_atx_title() -> None:
    assert first_heading("# Hello world\n\nbody\n", "ignored.md") == "Hello world"


def test_first_heading_falls_back_to_the_stem_when_there_is_no_heading() -> None:
    assert first_heading("just prose\n", "my-file.md") == "my file"


def test_iter_fenced_segments_splits_prose_from_fences() -> None:
    text = "see [x](a.md)\n\n```\n[y](b.md)\n```\nmore\n"
    parts = iter_fenced_segments(text)
    assert [flag for flag, _ in parts] == [False, True, False]
    assert parts[0][1] == "see [x](a.md)\n\n"
    assert parts[1][1] == "```\n[y](b.md)\n```\n"
    assert parts[2][1] == "more\n"


def test_iter_fenced_segments_treats_an_unclosed_fence_as_code() -> None:
    text = "prose\n```\n[y](b.md)\n"
    parts = iter_fenced_segments(text)
    assert parts == [(False, "prose\n"), (True, "```\n[y](b.md)\n")]


def test_rewrite_links_rebases_same_folder_and_parent_paths() -> None:
    text = "[sib](task-plane.md) [adr](../adr/0001-graph-with-loops.md#why)"
    out = rewrite_links(text, "architecture/overview.md")
    assert out == (
        "[sib](architecture/task-plane.md) "
        "[adr](adr/0001-graph-with-loops.md#why)"
    )


def test_rewrite_links_leaves_http_mailto_and_same_file_fragments() -> None:
    text = "[a](https://example.com/x.md) [b](mailto:ops@example.com) [c](#local)"
    assert rewrite_links(text, "architecture/overview.md") == text


def test_rewrite_links_does_not_touch_targets_inside_a_fence() -> None:
    text = "see [x](task-plane.md)\n\n```\n[y](task-plane.md)\n```\n"
    out = rewrite_links(text, "architecture/overview.md")
    assert out == "see [x](architecture/task-plane.md)\n\n```\n[y](task-plane.md)\n```\n"


def test_cli_help_documents_the_drift_check() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--check" in result.stdout
    assert "drifted from the topic files" in result.stdout
    assert "Compile docs/architecture2.md" in result.stdout

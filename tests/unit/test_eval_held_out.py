"""Summaries of the new measurement scripts."""

from __future__ import annotations

from ml.consistency.via_english import score
from ml.text.eval_held_out import POSTS, render


def test_held_out_table_names_the_wrong_ones() -> None:
    rows = {
        "true": [{"text": "a", "band": "false"}, {"text": "b", "band": "uncertain"}],
        "false": [{"text": "c", "band": "likely_false"}, {"text": "d", "band": "error"}],
    }
    text = render(rows)
    assert "| true | 2 | 1 | 1 | 0 | 0 |" in text and "| false | 2 | 1 | 0 | 0 | 1 |" in text
    assert "called misleading: a." in text
    assert [len(POSTS[k]) for k in ("true", "false")] == [27, 23]


def test_low_similarity_counts_as_a_mismatch() -> None:
    r = score([0.1, 0.3, 0.15, 0.4], [1, 1, 0, 0], threshold=0.2)
    assert (r["caught"], r["mismatches"], r["wrongly_flagged"], r["matched"]) == (1, 2, 1, 2)

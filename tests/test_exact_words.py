"""Test exact words and punctuation through the quote checking CLI."""

import subprocess
import sys
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "quote_check.py"


@pytest.mark.parametrize(
    "transcript,quote,expected_code,expected_word",
    [
        (
            "Ann: I will pay the invoice on March 3rd.",
            "I will not pay the invoice on March 3rd",
            3,
            "SIMILAR",
        ),
        (
            "Ann: Alice will pay the invoice on March 3rd.",
            "Alicia will pay the invoice on March 3rd",
            3,
            "SIMILAR",
        ),
        (
            "Ann: I will pay the invoice on March 3rd.",
            "I will pay the invoice on March 3rd",
            0,
            "FOUND",
        ),
        ("Ann: We said 'maybe next week' for delivery.", "maybe next week", 0, "FOUND"),
        ("Ann: I don't expect the invoice today.", "I don't expect the invoice today", 0, "FOUND"),
    ],
)
def test_quote_words(tmp_path, transcript, quote, expected_code, expected_word):
    """Distinguish changed words while preserving exact quotes and apostrophes."""
    source = tmp_path / "transcript.txt"
    source.write_text(transcript, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "quote", "--transcript", str(source), "--text", quote],
        capture_output=True,
        encoding="utf-8",
    )
    assert result.returncode == expected_code, result.stdout + result.stderr
    assert expected_word in result.stdout

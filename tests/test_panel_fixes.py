"""Exercise numeric accuracy in fuzzy matches through the quote CLI."""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "scripts", "quote_check.py")


def run_quote(tmp_path, quote):
    """Check one quote against a synthetic transcript and return the CLI result."""
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(
        "[00:12] Speaker 2: We agreed to pay 100 euros for the delivery.\n",
        encoding="utf-8",
    )
    return subprocess.run(
        [sys.executable, TOOL, "quote", "--transcript", str(transcript), "--text", quote],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )


def test_fuzzy_quote_rejects_changed_amount(tmp_path):
    """Guard against accepting a near-verbatim quote that changes the amount."""
    quote = "We agreed to pay 900 euros for the delivery"
    result = run_quote(tmp_path, quote)

    assert result.returncode == 3, result.stdout + result.stderr
    assert f'NOT IN TRANSCRIPT: "{quote}"' in result.stdout


def test_fuzzy_quote_accepts_typo_with_unchanged_amount(tmp_path):
    """Guard fuzzy matching for a spelling error when the amount stays the same."""
    result = run_quote(tmp_path, "We agreed to pay 100 euros for the delivry")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "SIMILAR(" in result.stdout
    assert "[00:12] Speaker 2" in result.stdout


import pytest


def run_quote_against_turn(tmp_path, turn, quote):
    """Run the quote CLI against one synthetic speaker turn and capture its verdict."""
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(f"Speaker 1: {turn}\n", encoding="utf-8")
    return subprocess.run(
        [sys.executable, TOOL, "quote", "--transcript", str(transcript), "--text", quote],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )


@pytest.mark.parametrize("minus", ["-", "\u2212"], ids=["ascii-minus", "unicode-minus"])
def test_quote_rejects_dropped_minus_sign(tmp_path, minus):
    """Guard against accepting a quote that drops an ASCII or Unicode minus sign."""
    turn = f"The balance was {minus}100 euros at the end of the month."
    quote = "the balance was 100 euros at the end"

    result = run_quote_against_turn(tmp_path, turn, quote)

    assert result.returncode == 3, result.stdout + result.stderr
    assert f'NOT IN TRANSCRIPT: "{quote}"' in result.stdout


@pytest.mark.parametrize(
    ("turn", "quote"),
    [
        (
            "The balance was -100 euros at the end of the month.",
            "the balance was -100 euros at the end",
        ),
        ("pages 10-20 are done today", "pages 10-20 are done today"),
    ],
    ids=["negative-balance", "page-range"],
)
def test_quote_finds_signed_amount_and_hyphenated_range(tmp_path, turn, quote):
    """Guard exact matches for a preserved minus sign and a hyphenated page range."""
    result = run_quote_against_turn(tmp_path, turn, quote)

    assert result.returncode == 0, result.stdout + result.stderr
    assert f'FOUND [line 1] Speaker 1: "{quote}"' in result.stdout

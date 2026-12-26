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
        encoding="utf-8",
        cwd=tmp_path,
    )


def test_fuzzy_quote_rejects_changed_amount(tmp_path):
    """Guard against accepting a near-verbatim quote that changes the amount."""
    quote = "We agreed to pay 900 euros for the delivery"
    result = run_quote(tmp_path, quote)

    assert result.returncode == 3, result.stdout + result.stderr
    assert f'NOT IN TRANSCRIPT: "{quote}"' in result.stdout


def test_fuzzy_quote_points_to_typo_with_unchanged_amount(tmp_path):
    """A spelling error is reported as SIMILAR with its place, and it is a finding."""
    result = run_quote(tmp_path, "We agreed to pay 100 euros for the delivry")

    assert result.returncode == 3, result.stdout + result.stderr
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
        encoding="utf-8",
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


@pytest.mark.parametrize(
    ("spoken_amount", "quoted_amount"),
    [
        ("1.5", "1–5"),
        ("1–5", "1.5"),
    ],
    ids=["decimal-to-range", "range-to-decimal"],
)
def test_quote_distinguishes_decimal_from_en_dash_range(
    tmp_path, spoken_amount, quoted_amount
):
    """Reject substitutions between a decimal and an en-dash range in either direction."""
    turn = f"We paid {spoken_amount} euros for each of the small parts."
    quote = f"We paid {quoted_amount} euros for each"

    result = run_quote_against_turn(tmp_path, turn, quote)

    assert result.returncode == 3, result.stdout + result.stderr
    assert f'NOT IN TRANSCRIPT: "{quote}"' in result.stdout


def test_quote_finds_exact_decimal_amount(tmp_path):
    """Find a verbatim excerpt that preserves the decimal point."""
    turn = "We paid 1.5 euros for each of the small parts."
    quote = "We paid 1.5 euros for each"

    result = run_quote_against_turn(tmp_path, turn, quote)

    assert result.returncode == 0, result.stdout + result.stderr
    assert f'FOUND [line 1] Speaker 1: "{quote}"' in result.stdout


def test_quote_finds_amount_without_thousands_separator(tmp_path):
    """Treat a thousands comma as optional when the numeric value stays the same."""
    turn = "We paid 1,000 euros for each of the small parts."
    quote = "We paid 1000 euros for each"

    result = run_quote_against_turn(tmp_path, turn, quote)

    assert result.returncode == 0, result.stdout + result.stderr
    assert f'FOUND [line 1] Speaker 1: "{quote}"' in result.stdout


def test_fuzzy_quote_rejects_typo_with_changed_decimal_amount(tmp_path):
    """Report the spelling typo alone as SIMILAR and reject it when the decimal point also changes."""
    turn = "... we agreed to pay 1.5 euros for the part ..."
    control = run_quote_against_turn(
        tmp_path, turn, "we agreed to pay 1.5 euros for the prt"
    )

    assert control.returncode == 3, control.stdout + control.stderr
    assert "SIMILAR(" in control.stdout

    quote = "we agreed to pay 15 euros for the prt"
    result = run_quote_against_turn(tmp_path, turn, quote)

    assert result.returncode == 3, result.stdout + result.stderr
    assert f'NOT IN TRANSCRIPT: "{quote}"' in result.stdout


@pytest.mark.parametrize(
    ("spoken_amount", "quoted_amount"),
    [
        pytest.param("1.05", "1.5", id="fractional-zero-dropped"),
        pytest.param("0.09", "0.08", id="last-fractional-digit-changed"),
        pytest.param("10.01", "100.1", id="decimal-point-moved"),
        pytest.param("2", "-2", id="negative-sign-added"),
        pytest.param("-2.5", "-2.6", id="negative-decimal-changed"),
        pytest.param("1,000", "10,000", id="grouped-magnitude-changed"),
        pytest.param("10–20", "11–20", id="range-start-changed"),
        pytest.param("10-20", "10-21", id="range-end-changed"),
    ],
)
def test_quote_rejects_other_changed_numbers(tmp_path, spoken_amount, quoted_amount):
    """Reject altered amounts even when the surrounding words match verbatim."""
    turn = f"The report listed {spoken_amount} euros as the final cost for the part."
    quote = f"The report listed {quoted_amount} euros as the final cost for the part"

    result = run_quote_against_turn(tmp_path, turn, quote)

    assert result.returncode == 3, result.stdout + result.stderr
    assert f'NOT IN TRANSCRIPT: "{quote}"' in result.stdout

"""Test number signs and punctuation in quote normalization."""

import importlib.util
from pathlib import Path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "quote_check.py"
SPEC = importlib.util.spec_from_file_location("quote_check", SCRIPT)
quote_check = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(quote_check)
norm = quote_check.norm


def test_decimal_point_is_preserved():
    """Keep a literal decimal point distinct from a word or a range."""
    assert norm("1.5") == "1.5"
    assert norm("1.5") != norm("1point5")
    assert norm("1.5") != norm("1-5")


def test_leading_decimal_point_is_preserved():
    """Keep a leading decimal point and the minus sign before it."""
    assert norm(".5") == ".5"
    assert norm(".5") != norm("5")
    assert norm("-.5") != norm(".5")


def test_exponent_sign():
    """Keep a negative exponent distinct from a positive exponent."""
    assert norm("1.5e-2") == norm("1.5e−2")
    assert norm("1.5e+2") == norm("1.5e2")
    assert norm("1.5e-2") != norm("1.5e+2")


@pytest.mark.parametrize("prefix", ["...", "…", "e.g."])
def test_minus_after_punctuation(prefix):
    """Keep a numeric minus sign immediately after an ellipsis or abbreviation."""
    assert norm(f"{prefix}-5") == norm(f"{prefix} -5")
    assert norm(f"{prefix}-5") != norm(f"{prefix}5")


def test_malformed_thousands_grouping():
    """Keep a comma inside a decimal from merging two numbers."""
    assert norm("1.2,345") == norm("1.2 345")
    assert norm("1.2,345") != norm("1.2345")
    assert norm("1,234.5") == norm("1234.5")


@pytest.mark.parametrize("separator", ["\u00a0", "\u202f"])
def test_no_break_space_groups_thousands(separator):
    """Join thousands grouped by a no-break space and preserve ordinary spaces."""
    assert norm(f"2{separator}500") == norm("2500")
    assert norm("2 500") != norm("2500")


def test_fullwidth_number():
    """Normalize fullwidth digits, decimal points, and signs to ASCII forms."""
    assert norm("－１２．５") == norm("-12.5")
    assert norm("－１２．５") != norm("12.5")


@pytest.mark.parametrize(
    ("written", "folded"),
    [("10⁶", "106"), ("1½", "11/2"), ("½", "12")],
)
def test_superscripts_and_fractions_are_preserved(written, folded):
    """Keep superscripts and fractions from folding into plain digits."""
    assert norm(written) == written
    assert norm(written) != norm(folded)


def test_quote_marks_and_contraction_apostrophes():
    """Remove surrounding quote marks and keep the apostrophe in don't."""
    assert norm("She said ‘don’t’ and “wait”.") == norm("She said don't and wait")
    assert norm("don’t") != norm("dont")

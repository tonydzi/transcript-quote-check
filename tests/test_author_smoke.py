"""Author smoke tests: the shipped fixtures and the README claims, run through the real CLI.

These complement tests/test_quote_check.py (written by a different model vendor). They guard the exact commands
shown in the README and the skill, so the documentation cannot drift from the code unnoticed.
"""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "scripts", "quote_check.py")
FIX = os.path.join(ROOT, "tests", "fixtures")


def run(*args, cwd=None):
    """Run the CLI with the current interpreter and return the CompletedProcess (text mode)."""
    return subprocess.run([sys.executable, TOOL, *args], capture_output=True, encoding="utf-8", cwd=cwd)


def test_readme_quickstart_bad_notes_exit_3():
    """Guards the README quickstart: one spliced and one missing quote give exit 3 with both verdicts."""
    r = run("quote", "--transcript", os.path.join(FIX, "transcript_bracketed.txt"),
            "--notes", os.path.join(FIX, "notes_bad.md"))
    assert r.returncode == 3
    assert "SPLICED [00:21] Speaker 1 + Speaker 2" in r.stdout
    assert "NOT IN TRANSCRIPT" in r.stdout


def test_clean_notes_exit_0_with_timestamps():
    """Guards the clean path: three real quotes are FOUND with the timestamp and label of their turn."""
    r = run("quote", "--transcript", os.path.join(FIX, "transcript_bracketed.txt"),
            "--notes", os.path.join(FIX, "notes.md"))
    assert r.returncode == 0
    assert "FOUND [00:12] Speaker 2" in r.stdout
    assert "FOUND [00:38] Speaker 1" in r.stdout


def test_plain_format_multiline_turn_and_line_number():
    """Guards the plain 'Speaker: text' shape: a continuation line joins its turn and ts is a line number."""
    r = run("quote", "--transcript", os.path.join(FIX, "transcript_plain.txt"),
            "--text", '"three times a week, mostly in the morning"')
    assert r.returncode == 0
    assert "FOUND [line 2] Speaker 2" in r.stdout


def test_hours_and_single_timestamp_in_brackets(tmp_path):
    """Guards the README claim that '[1:02:03] Name: text' (hours, no end time) is a turn."""
    t = tmp_path / "t.txt"
    t.write_text("[1:02:03] Speaker 1: the compost bin is full again today\n", encoding="utf-8")
    r = run("quote", "--transcript", str(t), "--text", '"compost bin is full"')
    assert r.returncode == 0
    assert "FOUND [1:02:03] Speaker 1" in r.stdout


def test_readme_draft_needs_ok():
    """Guards the README draft example: 'You said ...' is exit 3 until confirmed with --ok."""
    d = os.path.join(FIX, "draft.txt")
    assert run("draft", "--file", d).returncode == 3
    assert run("draft", "--file", d, "--ok", "You said the tomatoes").returncode == 0


def test_own_skill_doors_are_present(tmp_path):
    """Guards the shipped SKILL.md: every script it names exists in this repo, from any working directory."""
    r = run("doors", "--skill", os.path.join(ROOT, "skills", "transcript-quote-check", "SKILL.md"),
            cwd=str(tmp_path))
    assert r.returncode == 0
    assert "OK       scripts/quote_check.py" in r.stdout


def test_doors_ignores_product_name_and_placeholder(tmp_path):
    """Guards two false positives: 'node.js' is not a script and '<your_script>.py' is a placeholder."""
    s = tmp_path / "SKILL.md"
    s.write_text("node.js is needed to run `node build.mjs`\npython <your_script>.py\n", encoding="utf-8")
    r = run("doors", "--skill", str(s), cwd=str(tmp_path))
    assert r.returncode == 3
    assert "MISSING  build.mjs" in r.stdout
    assert "node.js" not in r.stdout.replace("node build.mjs", "")
    assert "scripts: 1, missing here: 1" in r.stdout

"""Exercise quote_check through its command line and its Python entry points."""

import importlib.util
import os
import subprocess
import sys

import pytest


SCRIPT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "quote_check.py"
)


@pytest.fixture(scope="module")
def quote_check():
    """Import the CLI module without changing the Python import path."""
    spec = importlib.util.spec_from_file_location("quote_check", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def transcript(tmp_path):
    """Provide two speakers with timed, continued, and plain turns."""
    path = tmp_path / "transcript.txt"
    path.write_text(
        "\ufeffWorkshop transcript\n"
        "[00:05 - 00:09] Speaker 1: Please sort the blue cards.\n"
        "Then stack the empty trays.\n"
        "\n"
        "[00:10] Speaker 1: Set the labels\n"
        "[00:12] Speaker 1: beside the pencils\n"
        "[00:14] Speaker 1: before the break\n"
        "[1:00:15 - 1:00:19] Speaker 2: Bring the spare clips.\n"
        "Speaker 2: The shelves are ready.\n",
        encoding="utf-8",
    )
    return path


def run_cli(*args):
    """Run the script as a separate process and capture its output."""
    return subprocess.run(
        [sys.executable, SCRIPT_PATH, *map(str, args)],
        capture_output=True,
        encoding="utf-8",
        check=False,
    )


def test_norm_preserves_words_and_apostrophes(quote_check):
    """Guard case folding, punctuation spacing, and typographic apostrophes."""
    assert quote_check.norm(" \tDON\u2019T, stack-blue.\n Tray 2! ") == (
        "don't stack blue tray 2"
    )


def test_load_transcript_parses_turns_and_continuations(quote_check, transcript):
    """Guard start timestamps, plain line numbers, and continuation text."""
    assert quote_check.load_transcript(transcript) == [
        {
            "ts": "00:05",
            "spk": "Speaker 1",
            "text": "Please sort the blue cards. Then stack the empty trays.",
        },
        {"ts": "00:10", "spk": "Speaker 1", "text": "Set the labels"},
        {"ts": "00:12", "spk": "Speaker 1", "text": "beside the pencils"},
        {"ts": "00:14", "spk": "Speaker 1", "text": "before the break"},
        {
            "ts": "1:00:15",
            "spk": "Speaker 2",
            "text": "Bring the spare clips.",
        },
        {"ts": "line 9", "spk": "Speaker 2", "text": "The shelves are ready."},
    ]


def test_extract_quotes_supports_three_styles_in_order(quote_check):
    """Guard all supported double-quote styles and ignore single quotes."""
    text = (
        '"sort the blue cards", \u201cstack the empty trays\u201d, '
        "\u00abbring the spare clips\u00bb, 'leave this alone'"
    )
    assert quote_check.extract_quotes(text) == [
        "sort the blue cards",
        "stack the empty trays",
        "bring the spare clips",
    ]


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("BLUE cards, then stack", ("found", "00:05", ["Speaker 1"])),
        (
            "set the labels beside the pencils before the break",
            ("found", "00:10", ["Speaker 1"]),
        ),
        (
            "before the break bring the spare clips",
            ("found", "00:14", ["Speaker 1", "Speaker 2"]),
        ),
        ("blue cards", ("skip", "", [])),
        ("water the garden tomorrow", ("missing", "", [])),
    ],
)
def test_find_quote_reports_timestamp_and_speakers(
    quote_check, transcript, phrase, expected
):
    """Guard exact matches, skipped phrases, and speaker attribution."""
    rows = quote_check.load_transcript(transcript)
    assert quote_check.find_quote(phrase, rows) == expected


def test_find_quote_requires_whole_words_for_exact_hits(quote_check):
    """Guard exact matching against a phrase embedded in a longer word."""
    rows = [{"ts": "00:01", "spk": "Speaker 1", "text": "superbobcat sat on"}]
    assert quote_check.find_quote("cat sat on", rows) == ("missing", "", [])


def test_short_embedded_word_is_not_a_match(quote_check):
    """Guard the specified whole-word example against fuzzy acceptance."""
    rows = [{"ts": "00:01", "spk": "Speaker 1", "text": "bobcat sat on"}]
    assert quote_check.find_quote("cat sat on", rows) == ("missing", "", [])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("alpha beta gamma yyy", ("fuzzy", "00:20", ["Speaker 2"])),
        ("alpha beta gammz yyy", ("missing", "", [])),
    ],
)
def test_find_quote_fuzzy_threshold(quote_check, text, expected):
    """Guard fuzzy acceptance at 17 of 20 matching characters and rejection below it."""
    rows = [{"ts": "00:20", "spk": "Speaker 2", "text": f"prefix {text} suffix"}]
    assert quote_check.find_quote("alpha beta gamma xxx", rows) == expected


def test_find_quote_fuzzy_search_stays_inside_one_turn(quote_check):
    """Guard against fuzzy hits assembled across separate turns."""
    rows = [
        {"ts": "00:20", "spk": "Speaker 1", "text": "alpha beta"},
        {"ts": "00:21", "spk": "Speaker 2", "text": "gamma yyy"},
    ]
    assert quote_check.find_quote("alpha beta gamma xxx", rows) == (
        "missing",
        "",
        [],
    )


def test_quote_cli_checks_notes_and_repeated_text(tmp_path, transcript):
    """Guard notes, quoted and bare text inputs, fuzzy hits, and short skips."""
    notes = tmp_path / "notes.txt"
    notes.write_text(
        'The notes quote "SORT THE BLUE CARDS" and '
        "\u201cset the labels beside the pencils before the break\u201d.\n"
        "They also quote \u00abthe shelves are ready\u00bb and \"blue cards\".\n",
        encoding="utf-8",
    )

    result = run_cli(
        "quote",
        "--transcript",
        transcript,
        "--notes",
        notes,
        "--text",
        '"stack the empty trays"',
        "--text",
        "bring the spare clps",
    )

    assert result.returncode == 0
    assert result.stdout.count("FOUND [") == 4
    assert "FOUND [00:05] Speaker 1" in result.stdout
    assert "FOUND [00:10] Speaker 1" in result.stdout
    assert "FOUND [line 9] Speaker 2" in result.stdout
    assert "SIMILAR(>=0.85) [1:00:15] Speaker 2" in result.stdout
    assert '"blue cards"' not in result.stdout


@pytest.mark.parametrize(
    ("phrase", "verdict"),
    [
        (
            "before the break bring the spare clips",
            "SPLICED [00:14] Speaker 1 + Speaker 2",
        ),
        ("water the garden tomorrow", "NOT IN TRANSCRIPT"),
    ],
)
def test_quote_cli_returns_findings_with_a_clean_quote(
    transcript, phrase, verdict
):
    """Guard exit 3 when either kind of finding follows a valid quote."""
    result = run_cli(
        "quote",
        "--transcript",
        transcript,
        "--text",
        "sort the blue cards",
        "--text",
        phrase,
    )

    assert result.returncode == 3
    assert "FOUND [00:05] Speaker 1" in result.stdout
    assert verdict in result.stdout


@pytest.mark.parametrize(
    "case", ["missing-transcript", "missing-notes", "no-turns", "no-input"]
)
def test_quote_cli_cannot_judge(tmp_path, transcript, case):
    """Guard exit 2 for missing inputs and an unparseable transcript."""
    if case == "missing-transcript":
        transcript = tmp_path / "missing-transcript.txt"
    elif case == "no-turns":
        transcript.write_text("Workshop transcript\n\nSome free text\n", encoding="utf-8")

    args = ["quote", "--transcript", transcript]
    if case == "missing-notes":
        args += ["--notes", tmp_path / "missing-notes.txt"]
    elif case != "no-input":
        args += ["--text", "sort the blue cards"]

    result = run_cli(*args)

    assert result.returncode == 2
    assert "CANNOT JUDGE" in result.stdout


def test_main_returns_exit_codes_and_prints_to_stdout(
    quote_check, transcript, capsys
):
    """Guard the imported entry point for clean, finding, and unusable input."""
    args = ["quote", "--transcript", str(transcript)]

    assert quote_check.main(args + ["--text", "sort the blue cards"]) == 0
    assert "FOUND [00:05] Speaker 1" in capsys.readouterr().out

    assert quote_check.main(args + ["--text", "water the garden tomorrow"]) == 3
    assert "NOT IN TRANSCRIPT" in capsys.readouterr().out

    assert quote_check.main(args) == 2
    assert "CANNOT JUDGE" in capsys.readouterr().out


@pytest.mark.parametrize(
    "line",
    [
        "You said the trays were empty.",
        "You asked for more labels.",
        "You mentioned the blue cards.",
        "Your idea was to stack the trays.",
        "As you said, the shelves are ready.",
        "Ты сказал, что полки готовы.",
    ],
)
def test_draft_cli_requires_confirmation(tmp_path, line):
    """Guard attribution detection and case-insensitive confirmation."""
    path = tmp_path / "draft.txt"
    path.write_text(line + "\n", encoding="utf-8")

    rejected = run_cli("draft", "--file", path)
    accepted = run_cli("draft", "--file", path, "--ok", line[1:-1].upper())

    assert rejected.returncode == 3
    assert "UNCONFIRMED ATTRIBUTION" in rejected.stdout
    assert accepted.returncode == 0
    assert "CONFIRMED line 1" in accepted.stdout
    assert "UNCONFIRMED ATTRIBUTION" not in accepted.stdout


def test_draft_cli_requires_a_match_on_each_line(tmp_path):
    """Guard per-line approval, repeated approvals, and blank fragments."""
    path = tmp_path / "draft.txt"
    path.write_text("You said blue cards.\nYou asked for clips.\n", encoding="utf-8")
    args = ["draft", "--file", path, "--ok", "BLUE CARDS", "--ok", " "]

    partial = run_cli(*args)
    accepted = run_cli(*args, "--ok", "FOR CLIPS")

    assert partial.returncode == 3
    assert "CONFIRMED line 1" in partial.stdout
    assert "UNCONFIRMED ATTRIBUTION line 2" in partial.stdout
    assert accepted.returncode == 0
    assert "CONFIRMED line 2" in accepted.stdout
    assert "UNCONFIRMED ATTRIBUTION" not in accepted.stdout


def test_draft_cli_applies_word_and_message_limits(tmp_path):
    """Guard inclusive limits and ignore blank lines in message counts."""
    path = tmp_path / "draft.txt"
    path.write_text("Sort the cards.\n \n\nStack the empty trays.\n", encoding="utf-8")
    args = ["draft", "--file", path]

    accepted = run_cli(*args, "--max-messages", 2, "--max-words", 4)
    words_only = run_cli(*args, "--max-messages", 2, "--max-words", 3)
    messages_only = run_cli(*args, "--max-messages", 1, "--max-words", 4)

    assert accepted.returncode == 0
    assert "TOO LONG" not in accepted.stdout
    assert "TOO MANY MESSAGES" not in accepted.stdout
    assert "UNCONFIRMED ATTRIBUTION" not in accepted.stdout
    assert words_only.returncode == 3
    assert "TOO LONG message 2" in words_only.stdout
    assert "TOO MANY MESSAGES" not in words_only.stdout
    assert messages_only.returncode == 3
    assert "TOO MANY MESSAGES" in messages_only.stdout
    assert "TOO LONG" not in messages_only.stdout


@pytest.mark.parametrize(("command", "option"), [("draft", "--file"), ("doors", "--skill")])
def test_file_based_commands_cannot_judge_missing_input(tmp_path, command, option):
    """Guard exit 2 when the requested draft or skill file is absent."""
    result = run_cli(command, option, tmp_path / "missing.txt")

    assert result.returncode == 2
    assert "CANNOT JUDGE" in result.stdout


def test_doors_cli_resolves_all_supported_locations(tmp_path, monkeypatch):
    """Guard the skill folder, project root, working directory, extra roots, and absolute paths."""
    project = tmp_path / "project"
    skill = project / "skills" / "sample" / "SKILL.md"
    working = tmp_path / "working"
    first_root = tmp_path / "first"
    second_root = tmp_path / "second"
    absolute_script = tmp_path / "absolute" / "check.pl"

    for path in [
        skill.parent / "local.py",
        project / "scripts" / "project.sh",
        working / "run.js",
        first_root / "one.mjs",
        second_root / "two.rb",
        absolute_script,
    ]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    monkeypatch.chdir(working)
    skill.write_text(
        "python3 local.py\n"
        "bash scripts/project.sh\n"
        "./run.js\n"
        "node one.mjs\n"
        "ruby two.rb\n"
        f'perl "{absolute_script.as_posix()}"\n',
        encoding="utf-8",
    )

    result = run_cli(
        "doors", "--skill", skill, "--root", first_root, "--root", second_root
    )

    assert result.returncode == 0
    assert "MISSING" not in result.stdout
    ok_lines = [line for line in result.stdout.splitlines() if line.startswith("OK ")]
    assert len(ok_lines) == 6
    for reference in (
        "local.py",
        "scripts/project.sh",
        "./run.js",
        "one.mjs",
        "two.rb",
        absolute_script.name,
    ):
        assert any(reference in line for line in ok_lines)


def test_doors_cli_reports_each_missing_reference_once(tmp_path, monkeypatch):
    """Guard missing scripts, duplicate references, and directories posing as files."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "absent.py").mkdir()
    skill = tmp_path / "SKILL.md"
    skill.write_text(
        "python absent.py\n"
        "python absent.py\n"
        "zsh ./other.sh\n"
        "See ignored.rb for background.\n",
        encoding="utf-8",
    )

    result = run_cli("doors", "--skill", skill)

    assert result.returncode == 3
    missing_lines = [
        line for line in result.stdout.splitlines() if line.startswith("MISSING")
    ]
    assert len(missing_lines) == 2
    assert any("absent.py" in line for line in missing_lines)
    assert any("./other.sh" in line for line in missing_lines)
    assert "ignored.rb" not in result.stdout


def test_doors_cli_accepts_no_runnable_references(tmp_path):
    """Guard prose mentions and interpreter lines without script references."""
    skill = tmp_path / "SKILL.md"
    skill.write_text("See example.py for background.\npython --version\n", encoding="utf-8")

    result = run_cli("doors", "--skill", skill)

    assert result.returncode == 0
    assert "example.py" not in result.stdout
    assert "MISSING" not in result.stdout


def test_doors_cli_skips_placeholder_paths(tmp_path, monkeypatch):
    """Guard placeholder paths against checks for their literal suffixes."""
    monkeypatch.chdir(tmp_path)
    skill = tmp_path / "SKILL.md"
    skill.write_text("python <placeholder>/template.py\n", encoding="utf-8")

    result = run_cli("doors", "--skill", skill)

    assert result.returncode == 0
    assert "MISSING" not in result.stdout
    assert "template.py" not in result.stdout

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""quote_check.py: a zero-token gate that stops an agent from putting words in someone's mouth after a call.

Why it exists: follow-ups, recaps and meeting notes written from a call transcript tend to carry "quotes"
that nobody said, quotes glued together from two speakers by the diarizer, and "as you said ..." lines
whose author was never checked. A prose rule does not hold that error back; an exit code does.

Subcommands:
  quote --transcript T (--notes FILE | --text "...")
      Every quoted phrase (3+ words, in "...", curly quotes or guillemets) is searched in a diarized
      transcript. Verdict per quote: FOUND / SIMILAR (with timestamp and speaker label), SPLICED (the
      quote runs across turns of different speakers) or NOT IN TRANSCRIPT.
  draft --file F [--ok "fragment"]... [--max-messages N] [--max-words N]
      Finds attribution to the other person ("you said / you asked / your idea ...") in a draft message.
      Every such line must be confirmed with --ok "<fragment of that line>" after the author checked
      who really said it. One non-empty line of the file is one message.
  doors --skill PATH [--root DIR]...
      Lists every script a SKILL.md tells the agent to run and checks that the file exists on this
      machine. A check that cannot run must be reported, not silently skipped.

Exit codes: 0 clean, 3 findings, 2 cannot judge (missing file, empty transcript, bad arguments).

What it does NOT do: it does not call any model or network, does not identify voices (a speaker label is
not a name), does not understand paraphrase, and does not edit your files. Python 3.9+, standard library only.
"""
import argparse
import difflib
import os
import re
import sys

# A fuzzy hit needs difflib.SequenceMatcher.ratio() >= this value between the normalized quote and a
# window of the same number of words inside ONE turn. A fuzzy hit is a FINDING that points to the closest
# real words, never a pass: letters cannot tell a typo from an added "not" or a swapped name.
FUZZY_THRESHOLD = 0.85
# Quotes shorter than this many words are skipped: one or two words match almost any transcript.
MIN_QUOTE_WORDS = 3
# An exact match is searched inside one turn first, then across 2 and 3 neighbouring turns.
MAX_WINDOW_TURNS = 3

# "[mm:ss - mm:ss] Speaker 2: text" (hours optional, an end time is optional: "[mm:ss] Name: text").
BRACKET_TURN = re.compile(
    r"^\[(\d{1,2}:\d{2}(?::\d{2})?)(?:\s*-\s*\d{1,2}:\d{2}(?::\d{2})?)?\]\s*([^:\[\]]{1,40}?)\s*:\s*(.*)$")
# "Name: text". The colon must be followed by whitespace, so "12:30 ..." and "https://..." are not turns.
PLAIN_TURN = re.compile(r"^([^:\[\]]{1,40}?):\s+(.*)$")
# Straight double quotes, guillemets, curly double quotes. Single quotes are not quotes here (apostrophes).
QUOTE = re.compile(r"«([^«»]{3,400})»|\"([^\"]{3,400})\"|“([^“”]{3,400})”")
# Attribution to the other person. English patterns plus Russian ones kept as data.
ATTRIBUTION = re.compile(
    r"\b("
    r"you (asked|said|mentioned|told|wanted|promised|were saying|liked|suggested|offered|agreed|confirmed"
    r"|noted|explained|recommended|proposed|pointed out)"
    r"|(as|like) you (said|asked|mentioned|noted|suggested|put it)"
    r"|your (idea|question|words|point|suggestion|comment|request)"
    r"|(ты|вы) (сказал|сказала|сказали|спросил|спросила|спросили|говорил|говорила|говорили"
    r"|упомянул|упомянула|упомянули|предложил|предложила|предложили)"
    r")\b", re.I)
# A line of a SKILL.md "runs a script" when it names an interpreter or starts a path with "./".
RUNNER = re.compile(r"(\b(python[0-9.]*|bash|zsh|sh|node|ruby|perl)\b|(^|[\s`\"'(])\./)")
# A script reference: an optional path prefix and a file name with a script extension.
SCRIPT = re.compile(r"([\w./~$\\{}:-]*?([A-Za-z_][\w.-]*?\.(?:py|sh|js|mjs|rb|pl)))(?![\w-])")
# Product names that look like script files and are never checked.
NOT_SCRIPTS = {"node.js"}


# Stands for a decimal point while punctuation is stripped; a private-use character, so no real text holds it.
_POINT = "\ue000"
# Fullwidth forms of ASCII ("１．５") read as ASCII. Only these: folding every compatibility form (NFKC) turned
# "10⁶" into "106" and "1½" into "11/2", so a quote of a different number was found. updated: 2026-12-24
_FULLWIDTH = {c: c - 0xFEE0 for c in range(0xFF01, 0xFF5F)}
# One number as written: digits with inner points and commas ("1,000.5", "1.2,345", "10.01").
_NUMBER = re.compile(r"\d[\d.,]*\d|\d")
# Thousands commas in the right places only: "1,000", "12,345,678", "3,500.75"; "0,125" is a decimal.
_THOUSANDS = re.compile(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?")
# The numbers of a normalized text, with sign and decimal point, apart from letters glued to them.
# An exponent belongs to its number: "1.5e2" is one number, not 1.5 and 2. updated: 2026-12-24
_NUMERIC = re.compile(r"(?:minus)?(?:\d+(?:\.\d+)*|\.\d+)(?:e(?:minus)?\d+)?")


def _number(m):
    """Normalize one number: drop well-formed thousands commas, shield every decimal point between digits.

    A comma that does not group thousands ("1.2,345") stays and later becomes a space, so two readings
    are never merged into one number. Digits behind a leading point (".1,234") are a fraction and have no
    thousands. updated: 2026-12-24"""
    t = m.group(0)
    if _THOUSANDS.fullmatch(t) and m.string[m.start() - 1:m.start()] != _POINT:
        t = t.replace(",", "")
    return re.sub(r"(?<=\d)\.(?=\d)", _POINT, t)


def norm(s):
    """Normalize text for matching: fullwidth digits, points and letters become ASCII, lower case, typographic apostrophe to ASCII, punctuation to spaces, whitespace collapsed.
    Letters of any alphabet and digits are kept, also "½" and "⁶", which never turn into plain digits. A minus sign in front of a number is kept as the token
    prefix "minus" ("-100" and "−100" become "minus100"), so a quote that drops or adds the sign does not
    match. A hyphen between digits ("10-20", "2026-12-22") is not a sign.
    A decimal point stays a point ("1.5" -> "1.5", ".5" -> ".5"), so "1.5" is neither the range "1-5" nor
    the whole number "5", and no word of the text can stand in for it. A thousands comma is dropped only
    in a well-formed number ("1,000" -> "1000"; "1.2,345" stays two numbers).
    Input and output are str. updated: 2026-12-24"""
    s = s.replace(_POINT, " ").translate(_FULLWIDTH)
    s = s.lower().replace("’", "'")
    # A no-break or thin space groups thousands like a comma. An ordinary space does not: "2 500ml bottles" are two
    # bottles, and a missed quote is better than a wrong number confirmed. Only in a number that stands alone,
    # so the "2 500" of "1.5e-2 500" or of "1.2 500" stays two numbers.
    s = re.sub(r"(?<!\w)(?<!\d[.,])(?<!e[-−+])[1-9]\d{0,2}(?:[\u00a0\u202f\u2009]\d{3})+(?!\w)",
               lambda m: re.sub(r"\D", ",", m.group(0)), s)
    # The sign of an exponent is part of the number: "1.5e-2" -> "1.5eminus2", "1.5e+2" -> "1.5e2". Only a
    # plain number may stand in front of the "e", so an identifier like "3f2e-41d4" is left alone.
    # Punctuation in front ("...1.5e-2", "offset,1.5e-2", "e.g.1.5e-2") never hides the sign. updated: 2026-12-24
    s = re.sub(r"(?<!\w)(\.?\d[\d.,]*)e([-−+])(?=\d)",
               lambda m: m.group(1) + ("e" if m.group(2) == "+" else "eminus"), s)
    # A leading decimal point (".5") is part of the number too, unless it ends a word or another number.
    # A comma before it only separates list items ("2,.5"). updated: 2026-12-24
    # It is shielded before the sign rule, so "-.5" keeps both its sign and its point.
    s = re.sub(r"(?<![\w.])\.(?=\d)", _POINT, s)
    # A dot blocks the minus only behind a digit ("1.-5"); "…-0.5" and "e.g.-5" keep it. updated: 2026-12-24
    s = re.sub(r"(?<!\w)(?<!\d\.)[-−](?=[\d" + _POINT + r"])", " minus", s)
    s = _NUMBER.sub(_number, s)
    s = re.sub(r"[^\w\s'" + _POINT + r"]", " ", s)
    s = re.sub(r"(?<!\w)'|'(?!\w)", " ", s)  # quote marks around words go, the apostrophe in "don't" stays
    return re.sub(r"\s+", " ", s).replace(_POINT, ".").strip()


def read_lines(path):
    """Read a text file as UTF-8 and return its lines. Undecodable bytes are replaced, not fatal."""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def load_transcript(path):
    """Parse a diarized transcript into a list of turns: {"ts": str, "spk": str, "text": str}.

    Supported line shapes:
      [mm:ss - mm:ss] Speaker 2: text     (also [h:mm:ss - h:mm:ss] and a single [mm:ss])
      Speaker 2: text  /  Name: text      (no timestamp; "ts" becomes "line N")
    A non-empty line that is neither shape continues the previous turn (multi-line turns). Lines before
    the first turn (a title, for example) are ignored.
    Does NOT parse subtitle files (SRT/VTT), JSON exports or "mm:ss Name: text" without brackets.
    """
    rows = []
    for n, raw in enumerate(read_lines(path), 1):
        line = raw.strip().lstrip("﻿")
        if not line:
            continue
        m = BRACKET_TURN.match(line)
        if m:
            rows.append({"ts": m.group(1), "spk": m.group(2).strip(), "text": m.group(3)})
            continue
        m = PLAIN_TURN.match(line)
        if m:
            rows.append({"ts": "line %d" % n, "spk": m.group(1).strip(), "text": m.group(2)})
        elif rows:
            rows[-1]["text"] += " " + line
    return rows


def find_quote(q, rows):
    """Search one quote in the turns. Returns (status, ts, speakers).

    status: "skip" (under MIN_QUOTE_WORDS words), "found" (exact after normalization), "fuzzy"
    (ratio >= FUZZY_THRESHOLD inside one turn; a quote that is only a part of longer transcript words is
    never a fuzzy hit) or "missing". ts is the timestamp of the first turn of the
    matching window. speakers is the sorted list of speaker labels whose turns the quote really overlaps;
    more than one label means the quote was spliced across speakers.
    Exact matching is on whole words and tries 1, then 2, then 3 neighbouring turns, so a quote that
    spans more than MAX_WINDOW_TURNS turns is reported as missing.
    """
    nq = norm(q)
    if len(nq.split()) < MIN_QUOTE_WORDS:
        return ("skip", "", [])
    texts = [norm(r["text"]) for r in rows]
    needle = " " + nq + " "
    for w in range(1, MAX_WINDOW_TURNS + 1):
        for i in range(len(rows) - w + 1):
            parts = texts[i:i + w]
            # Padding with spaces makes the substring search match whole words only.
            k = (" " + " ".join(parts) + " ").find(needle)
            if k < 0:
                continue
            # k is the offset of the quote in the joined text; collect the turns it overlaps by characters.
            spk, pos = [], 0
            for j, t in enumerate(parts):
                lo, hi = pos, pos + len(t)
                if k < hi and k + len(nq) > lo:
                    spk.append(rows[i + j]["spk"])
                pos = hi + 1
            return ("found", rows[i]["ts"], sorted(set(spk)))
    # Fuzzy pass: slide a window of the quote's word count over each single turn.
    n = len(nq.split())
    best = (0.0, None, None)
    for i in range(len(rows)):
        words = texts[i].split()
        for j in range(0, max(1, len(words) - n + 1)):
            window = " ".join(words[j:j + n])
            if nq in window:
                # The quote sits inside longer words ("cat sat on" in "bobcat sat on"): the exact pass
                # already refused it on word boundaries, so the fuzzy pass must not let it back in.
                continue
            if _NUMERIC.findall(nq) != _NUMERIC.findall(window):
                # Numbers must match exactly: "pay 100 euros" vs "pay 900 euros" is 0.96 similar and
                # would pass as a near match, although the quote changes the fact. Only the numbers are
                # compared, so a typo in a unit glued to one ("1.5km" / "1.5mk") is still a near match.
                # updated: 2026-12-24
                continue
            r = difflib.SequenceMatcher(None, nq, window).ratio()
            if r > best[0]:
                best = (r, rows[i]["ts"], rows[i]["spk"])
    if best[0] >= FUZZY_THRESHOLD:
        return ("fuzzy", best[1], [best[2]])
    return ("missing", "", [])


def extract_quotes(text):
    """Return every quoted phrase found in text (straight, curly or guillemet double quotes)."""
    return [a or b or c for a, b, c in QUOTE.findall(text)]


def cmd_quote(a):
    """quote: check every quotation from --notes and --text against the transcript.

    Prints one verdict line per checked quote and a summary line. Returns 0 when every checked quote sits
    word for word inside turns of one speaker label, 3 when any quote is only similar, spliced or missing,
    2 when the transcript or notes file is missing or the transcript has no parsable turns.
    updated: 2026-12-22
    """
    if not a.notes and not a.text:
        print("CANNOT JUDGE: give --notes FILE or --text \"...\"")
        return 2
    if not os.path.isfile(a.transcript):
        print("CANNOT JUDGE: no such file %s" % a.transcript)
        return 2
    rows = load_transcript(a.transcript)
    if not rows:
        print("CANNOT JUDGE: no turns like '[mm:ss - mm:ss] Speaker 2: text' or 'Name: text' in the transcript")
        return 2
    quotes = []
    if a.notes:
        if not os.path.isfile(a.notes):
            print("CANNOT JUDGE: no such file %s" % a.notes)
            return 2
        for line in read_lines(a.notes):
            quotes += extract_quotes(line)
    for t in a.text or []:
        # A --text value without quotation marks is treated as one quote.
        quotes += extract_quotes(t) or [t]
    bad = checked = 0
    for q in quotes:
        st, ts, spk = find_quote(q, rows)
        if st == "skip":
            continue
        checked += 1
        if st == "missing":
            bad += 1
            print("NOT IN TRANSCRIPT: \"%s\"  -> find the source or drop the quotation marks" % q)
        elif len(spk) > 1:
            bad += 1
            print("SPLICED [%s] %s: \"%s\"  -> split it by speaker; nobody said this as one phrase"
                  % (ts, " + ".join(spk), q))
        elif st == "fuzzy":
            bad += 1
            print("SIMILAR(>=%.2f) [%s] %s: \"%s\"  -> not the exact words: copy them from the transcript or "
                  "drop the quotation marks" % (FUZZY_THRESHOLD, ts, spk[0], q))
        else:
            print("FOUND [%s] %s: \"%s\"  (a speaker label is not a name: confirm who that speaker is)"
                  % (ts, spk[0], q))
    print("quotes checked: %d, findings: %d" % (checked, bad))
    return 3 if bad else 0


def cmd_draft(a):
    """draft: find attribution to the other person in a draft and require an explicit --ok for each line.

    A line with an attribution pattern is confirmed when any --ok fragment (case-insensitive, non-empty)
    is a substring of that line. Optional limits: --max-words per message and --max-messages per draft,
    where one non-empty line is one message. Returns 0 clean, 3 on any finding, 2 when the file is missing.
    """
    if not os.path.isfile(a.file):
        print("CANNOT JUDGE: no such file %s" % a.file)
        return 2
    oks = [o.strip().lower() for o in (a.ok or []) if o.strip()]
    lines = read_lines(a.file)
    bad = 0
    for n, line in enumerate(lines, 1):
        if not ATTRIBUTION.search(line):
            continue
        # --ok is matched as a lower-case substring of the line: the caller confirms a fragment, not a regex.
        if any(o in line.lower() for o in oks):
            print("CONFIRMED line %d: %s" % (n, line.strip()))
        else:
            bad += 1
            print("UNCONFIRMED ATTRIBUTION line %d: %s" % (n, line.strip()))
            print("   -> did they say it (their own message or their voice)? yes: --ok \"<fragment>\";"
                  " no: rewrite it as a topic without 'you said/asked'")
    msgs = [l.strip() for l in lines if l.strip()]
    if a.max_words is not None:
        for n, m in enumerate(msgs, 1):
            w = len(m.split())
            if w > a.max_words:
                bad += 1
                print("TOO LONG message %d: %d words > limit %d" % (n, w, a.max_words))
    if a.max_messages is not None and len(msgs) > a.max_messages:
        bad += 1
        print("TOO MANY MESSAGES: %d > limit %d: merge or cut" % (len(msgs), a.max_messages))
    print("draft findings: %d" % bad)
    return 3 if bad else 0


def resolve_script(ref, name, skilldir, roots):
    """Return the first existing file for a script reference from a SKILL.md, or None.

    ref is the path as written (with ~, $VAR or ${VAR} expanded), name is its file name. An absolute path
    is checked as is. A relative path is tried against: the skill folder, the folder two levels up (the
    repository root for skills/<name>/SKILL.md), the current directory and every --root DIR; in each of
    them both the written relative path and the bare file name are tried. No recursive search.
    """
    p = os.path.expanduser(os.path.expandvars(ref)).replace("\\", "/")
    if re.match(r"^[A-Za-z]:/", p) and os.name != "nt":
        p = name  # a Windows drive path cannot exist here: look for the file by name instead
    if os.path.isabs(p):
        cands = [p]
    else:
        bases = [skilldir, os.path.normpath(os.path.join(skilldir, "..", "..")), os.getcwd()] + list(roots)
        cands = [os.path.join(b, p) for b in bases] + [os.path.join(b, name) for b in bases]
    return next((c for c in cands if os.path.isfile(c)), None)


def cmd_doors(a):
    """doors: list every script the SKILL.md tells the agent to run and check that it exists here.

    Only lines that name an interpreter (python, bash, sh, zsh, node, ruby, perl) or start a path with
    "./" are read. References whose token holds a "<placeholder>" are skipped. Each distinct reference is checked once.
    Returns 0 when all exist (or none are named), 3 when any is missing, 2 when the SKILL.md is missing.
    """
    if not os.path.isfile(a.skill):
        print("CANNOT JUDGE: no such file %s" % a.skill)
        return 2
    skilldir = os.path.dirname(os.path.abspath(a.skill))
    seen, missing = [], []
    for line in read_lines(a.skill):
        if not RUNNER.search(line):
            continue
        for m in SCRIPT.finditer(line):
            full, name = m.group(1), m.group(2)
            ref = full.strip("`\"' ")
            # The whitespace-delimited token around the match: "<dir>/tool.py" is a placeholder, not a path.
            token = line[line.rfind(" ", 0, m.start()) + 1:].split(" ", 1)[0]
            if ref in seen or "<" in token or ">" in token or name.lower() in NOT_SCRIPTS:
                continue
            seen.append(ref)
            if resolve_script(ref, name, skilldir, a.root or []):
                print("OK       %s" % ref)
            else:
                missing.append(ref)
                print("MISSING  %s  -> the check that uses it did NOT run: install the script or say so"
                      " in your report" % ref)
    print("scripts: %d, missing here: %d" % (len(seen), len(missing)))
    return 3 if missing else 0


def build_parser():
    """Build the argparse parser with the three subcommands (quote, draft, doors)."""
    ap = argparse.ArgumentParser(
        description="Zero-token gate against invented, spliced or unverified quotes from a call transcript.",
        epilog="Exit codes: 0 clean, 3 findings, 2 cannot judge.")
    sp = ap.add_subparsers(dest="cmd", required=True)
    q = sp.add_parser("quote", help="check every quotation against a diarized transcript")
    q.add_argument("--transcript", required=True, help="transcript file: '[mm:ss - mm:ss] Speaker 2: text' "
                   "or 'Name: text' lines")
    q.add_argument("--notes", help="file with notes, a recap or a draft; every quoted phrase in it is checked")
    q.add_argument("--text", action="append", help="text with quoted phrases (repeatable); without quotation "
                   "marks the whole value is one quote")
    d = sp.add_parser("draft", help="require confirmation for every 'you said ...' line of a draft")
    d.add_argument("--file", required=True, help="draft file; one non-empty line is one message")
    d.add_argument("--ok", action="append", help="fragment of a line whose author you verified (repeatable)")
    d.add_argument("--max-messages", type=int, help="finding when the draft has more messages than N")
    d.add_argument("--max-words", type=int, help="finding when a message has more words than N")
    o = sp.add_parser("doors", help="check that every script a SKILL.md runs exists on this machine")
    o.add_argument("--skill", required=True, help="path to the SKILL.md")
    o.add_argument("--root", action="append", help="extra folder to look for the scripts in (repeatable)")
    return ap


def main(argv=None):
    """CLI entry point. argv defaults to sys.argv[1:]. Returns the exit code (0, 2 or 3)."""
    for stream in (sys.stdout, sys.stderr):
        try:  # quotes may carry any alphabet; never crash on a non-UTF-8 console
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    a = build_parser().parse_args(argv)
    return {"quote": cmd_quote, "draft": cmd_draft, "doors": cmd_doors}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())

---
name: transcript-quote-check
description: "Before sending a follow-up, recap or meeting notes written from a call transcript, check every quotation against the transcript and confirm every 'you said ...' line. Use when writing a follow-up after a call, a meeting recap, call notes with quotes, or any message that says what the other person said."
---

# Transcript quote check: no invented quotes after a call

A message written from a call transcript can carry three kinds of false words: a quote nobody said, a quote
glued from two speakers by the diarizer, and a "you said ..." line whose author was never checked. This skill
runs one local script that turns each of them into an exit code. It calls no model and no network.

The repository root is the folder that contains `scripts/quote_check.py`. If this skill was copied without
the repository, clone it first: `git clone https://github.com/tonydzi/transcript-quote-check`.

## When to use

- You write a follow-up, a recap or meeting notes from a call transcript.
- Your notes or draft contain a quotation ("...") of something said on the call.
- Your draft tells the other person what they said, asked, promised or suggested.

Do not use it to decide WHO a speaker label is: "Speaker 2" is a label from the diarizer, not a name. The
script tells you which label said a phrase; matching the label to a person is your job (their voice in the
recording, their name said aloud, their own written message).

## Steps

1. **Check that the script is here** (once per machine):
   ```sh
   python scripts/quote_check.py doors --skill skills/transcript-quote-check/SKILL.md
   ```
   Exit 3 means a script this skill needs is missing. Install it or say in your report that the check did not run.
2. **Get the transcript as a text file** with one turn per line: `[mm:ss - mm:ss] Speaker 2: text` or
   `Name: text`. Any recorder that exports a diarized transcript works.
3. **Check every quotation** in your notes, and again in the final draft:
   ```sh
   python scripts/quote_check.py quote --transcript call.txt --notes notes.md
   python scripts/quote_check.py quote --transcript call.txt --text '"the phrase you want to quote"'
   ```
   - `FOUND [ts] Speaker N`: the phrase is in one speaker's turns. Listen to or read that place before you
     attribute it to a person.
   - `SIMILAR(>=0.85)`: a close but not exact phrase (exit 3; the meaning may be reversed). Copy the wording from the transcript or drop the quotation marks.
   - `SPLICED`: the phrase runs across two speakers. Nobody said it. Split it or drop it.
   - `NOT IN TRANSCRIPT`: find the real source (a chat message, an email) or drop the quotation marks.
4. **Check the draft for attribution**. One non-empty line is one message:
   ```sh
   python scripts/quote_check.py draft --file draft.txt
   ```
   For each `UNCONFIRMED ATTRIBUTION` line: verify that the other person said it. Verified: rerun with
   `--ok "<fragment of that line>"`. Not verified: rewrite the line as a topic ("about the watering schedule")
   without "you said / you asked".
5. **Optional length limits** for chat messages: `--max-messages N` and `--max-words N`.
6. **Send only on exit 0** of both `quote` and `draft`. Sending is outside this skill.

## Checks before you say done

- `quote` ran on the final text and exited 0 (not on an earlier version of the notes).
- `draft` exited 0, and every `--ok` you passed stands for a check you really made.
- Every FOUND quote is attributed to a person only after you matched the speaker label to that person.
- Exit 2 ("CANNOT JUDGE") is not a pass: fix the path or the transcript format and rerun.
- If a check could not run, your report says so in plain words.

## Failure modes

- **The transcript has no parsable turns** (exit 2): it is a subtitle file, JSON or lines like
  `00:12 Name: text` without brackets. Convert it to one of the two supported shapes.
- **A real quote is reported NOT IN TRANSCRIPT**: you paraphrased it, it spans more than 3 turns, or the
  recorder misheard a word. Quote the transcript wording or drop the quotation marks.
- **The diarizer put two people under one label**: the script cannot see that and prints FOUND. Check by ear
  when the quote matters.
- **A wide `--ok`** such as `--ok "you"` confirms every line. Pass a fragment that identifies one line.
- **Attribution in a form the patterns do not know** ("that was your call", "per your note") is not flagged.
  Read the draft yourself as well.
- **Quotes of one or two words** are skipped, and quotes in single quotation marks are not read.

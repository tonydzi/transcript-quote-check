# transcript-quote-check

After a call, an AI agent writes the follow-up and puts words in the other person's mouth: a "quote" nobody said,
a phrase glued together from two speakers, or a confident "as you said ..." that was never checked.
This tool stops that before the message is sent.

One local script checks every quotation against the diarized transcript and makes every "you said ..." line of a
draft be confirmed by hand. It returns an exit code, so an agent cannot skip it quietly. It also ships as an agent
skill for Claude Code, Codex, Cursor and Gemini CLI.

- Python 3.9+, standard library only. No model calls, no network, no API keys: zero tokens.
- Works with a diarized transcript from any recorder, as long as it is text with one turn per line.
- Exit codes: `0` clean, `3` findings, `2` cannot judge (missing file, empty transcript).

## Quickstart

```sh
git clone https://github.com/tonydzi/transcript-quote-check
cd transcript-quote-check
python scripts/quote_check.py quote --transcript tests/fixtures/transcript_bracketed.txt --notes tests/fixtures/notes_bad.md
```

Output (exit code 3):

```
SPLICED [00:21] Speaker 1 + Speaker 2: "need more than that in July? Probably yes"  -> split it by speaker; nobody said this as one phrase
NOT IN TRANSCRIPT: "we should buy a second hose next spring"  -> find the source or drop the quotation marks
quotes checked: 2, findings: 2
```

Then the draft:

```sh
python scripts/quote_check.py draft --file tests/fixtures/draft.txt
```

```
UNCONFIRMED ATTRIBUTION line 2: You said the tomatoes need a fourth watering day, so I put Saturday on the calendar.
   -> did they say it (their own message or their voice)? yes: --ok "<fragment>"; no: rewrite it as a topic without 'you said/asked'
draft findings: 1
```

After you checked who said it, confirm the line (exit code 0):

```sh
python scripts/quote_check.py draft --file tests/fixtures/draft.txt --ok "You said the tomatoes"
```

## Commands and options

| Command | Flag | Meaning |
|---|---|---|
| `quote` | `--transcript T` | Transcript file (required) |
| `quote` | `--notes FILE` | Notes, recap or draft; every quoted phrase in it is checked |
| `quote` | `--text "..."` | Text with quoted phrases, repeatable; without quotation marks the whole value is one quote |
| `draft` | `--file F` | Draft file (required); one non-empty line is one message |
| `draft` | `--ok "fragment"` | Fragment of a line whose author you verified, repeatable, case-insensitive |
| `draft` | `--max-messages N` | Finding when the draft has more than N messages |
| `draft` | `--max-words N` | Finding when a message has more than N words |
| `doors` | `--skill PATH` | A SKILL.md; every script it tells the agent to run must exist on this machine |
| `doors` | `--root DIR` | Extra folder to look for those scripts in, repeatable |

`quote` needs `--notes` or `--text` (both are allowed together).

## How it works

**Transcript.** Two line shapes are read:

```
[00:12 - 00:21] Speaker 2: Sure. Right now we water the raised beds three times a week.
Speaker 2: Sure. Right now we water the raised beds three times a week.
```

Hours and the end time are optional in the brackets (`[1:02:03]` works). In the plain shape there is no timestamp,
so verdicts show the line number (`[line 2]`). A line that is neither shape continues the previous turn.

**quote.** A quotation is text of 3 or more words inside `"..."`, curly double quotes or guillemets. The quote
and every turn are normalized (lower case, punctuation removed) and matched on whole words:

1. Exact match inside one turn, then across 2 and 3 neighbouring turns. The speakers of the turns the quote really
   overlaps are collected. One speaker label: `FOUND [timestamp] Speaker`. Two or more: `SPLICED`.
2. No exact match: a fuzzy pass with `difflib.SequenceMatcher` over each single turn. A ratio of `0.85` or
   higher prints `SIMILAR(>=0.85)` with the place of the closest words. The threshold is the constant `FUZZY_THRESHOLD` in the script.
3. Otherwise `NOT IN TRANSCRIPT`.

`SIMILAR`, `SPLICED` and `NOT IN TRANSCRIPT` give exit code 3: an added "not" is also "similar", so only exact words pass. `FOUND` always reminds you that a speaker label is not a name.

**draft.** Lines that attribute something to the reader are found by patterns: "you said / asked / mentioned / told /
wanted / promised / suggested / agreed ...", "as you said", "like you said", "your idea / question / point /
suggestion ...", plus the Russian equivalents. Each such line is a finding until you pass `--ok` with a fragment of
it. The flag is a deliberate act: you state that you checked who said it.

**doors.** Reads a SKILL.md, takes the lines that name an interpreter (`python`, `bash`, `sh`, `zsh`, `node`,
`ruby`, `perl`) or a `./` path, and checks that every script on them (`.py .sh .js .mjs .rb .pl`) exists: an
absolute path as written, a relative path in the skill folder, two levels above it, the current directory and
every `--root`. A missing script means the check that uses it did not run, and that has to be reported.

## Limits

- It finds words, not meaning. A paraphrase in quotation marks is reported as `NOT IN TRANSCRIPT`.
- It does not identify voices. If the diarizer put two people under one label, a spliced quote prints `FOUND`.
- A quote that spans more than 3 turns is reported as missing. The fuzzy pass looks inside one turn only.
- A quote that is only a part of longer transcript words ("cat sat on" against "bobcat sat on") is reported as
  missing, not as similar.
- Not supported: subtitle files (SRT, VTT), JSON exports, lines like `00:12 Name: text` without brackets.
  Speaker labels longer than 40 characters are not recognized.
- In the plain shape, any line `Word: text` becomes a turn (a `Note: ...` line too), and text after the last
  turn (a summary at the end of the file) is joined to that turn.
- Quotes of 1 or 2 words are skipped. Single quotation marks are not read as quotes. A quote must sit on one line.
- Attribution is matched by a fixed pattern list (English and Russian). Other wording ("per your note") passes.
- `--ok` is a substring test: a short fragment such as "you" confirms every line.
- `doors` does not search folders recursively and does not check that a script works, only that the file exists.

## Install as an agent plugin or skill

The skill lives in [`skills/transcript-quote-check/SKILL.md`](skills/transcript-quote-check/SKILL.md) in the open
Agent Skills format (YAML frontmatter `name` + `description`). It covers when to use the skill, the steps, the checks
to run before saying done, and the known failure modes.
The skill calls `scripts/quote_check.py`, so the agent needs the repository (a plugin install brings it along).

- **Any agent, one command** ([skills CLI](https://github.com/vercel-labs/skills)):
  `npx skills add tonydzi/transcript-quote-check`
- **Claude Code plugin** (manifest `.claude-plugin/plugin.json`, marketplace `.claude-plugin/marketplace.json`):
  `/plugin install transcript-quote-check --marketplace tonydzi/transcript-quote-check`
  (older Claude Code: `/plugin marketplace add tonydzi/transcript-quote-check`, then `/plugin install transcript-quote-check@transcript-quote-check`).
- **Codex plugin** (manifest `.codex-plugin/plugin.json`, icon `assets/icon.png`): add this repository as a plugin
  source in Codex and install `transcript-quote-check`, or copy `skills/transcript-quote-check` into `~/.agents/skills/`.
- **Gemini CLI extension** (manifest `gemini-extension.json`):
  `gemini extensions install https://github.com/tonydzi/transcript-quote-check`
- **Manual:** copy `skills/transcript-quote-check` to `~/.claude/skills/` (Claude Code) or to the skills folder your agent reads,
  or point the agent at `SKILL.md` ("follow skills/transcript-quote-check/SKILL.md").

## Security

See [SECURITY.md](SECURITY.md): report through a private GitHub security advisory. The tool makes no network
calls, uses no credentials, reads only the files you name and writes nothing.

## Tests

```sh
python -m pytest -q
```

The tests run without network. `tools/make_icon.py` redraws `assets/icon.png` with the standard library only.

## Who made this

Anton Dziatkovskii, engineer at Palo Alto AI Research Lab - https://github.com/tonydzi

## License

MIT, see [LICENSE.md](LICENSE.md). Copyright 2026 Anton Dziatkovskii.

# Security policy

## Reporting a vulnerability

Please report security issues privately through a GitHub security advisory:
open https://github.com/tonydzi/transcript-quote-check/security/advisories/new
(repository tab **Security** -> **Report a vulnerability**). Do not open a public issue for a vulnerability.
You should get a first answer within 7 days.

## What this tool touches

- **Network:** none. The script makes no network calls and calls no model.
- **Credentials:** none. It reads no API keys, tokens or passwords and needs no account.
- **Files:** it only reads the files you name (`--transcript`, `--notes`, `--file`, `--skill`) and, for `doors`,
  checks whether the script paths named in that SKILL.md exist (in the skill folder, two levels above it, the
  current directory and every `--root`). It writes nothing: verdicts go to standard output.
- **Environment:** `doors` expands `~` and `$VAR` in script paths with the values of your environment to test
  whether the file exists. The expanded path is not printed.
- **Your transcript:** it stays on your machine. Quotes that you pass in are echoed to standard output, so treat
  the output like the transcript itself.

Relevant reports include, for example: a crafted transcript, notes file or SKILL.md that makes the tool execute
code, write a file, or report a clean exit code (0) for a quotation that is not in the transcript.

## Supported versions

Only the latest commit on `main` is supported.

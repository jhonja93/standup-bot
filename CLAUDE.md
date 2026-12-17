# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A Python 3.9+ package (`standup_bot/`, stdlib only plus `holidays`), installed with `pipx install git+…@vX.Y.Z` (never by name: `standup-bot` on PyPI is someone else's project). All the bot logic is in `standup_bot/cli.py`. `installer.py` holds `install`/`uninstall`, and `systemd/` and `config.example.env` are package data. A systemd user timer runs it daily at 05:00. It collects the user's activity since the last report, renders a standup update, and sends it to Telegram. `README.md` is the user-facing doc. Keep it in sync when you change config keys, flags or behavior: its config table is the only list of config keys.

## Commands

```bash
python3 -m unittest discover tests                                   # all tests
python3 -m unittest tests.test_calendar                              # one module
python3 -m unittest tests.test_birthday.SendBirthdayTest.test_sends_once_per_year   # one test

./standup.py --dry-run --force             # print today's report; sends nothing, checkpoint untouched
./standup.py --dry-run --force --no-llm    # same, plain template (no Claude call)
./standup.py --force --no-checkpoint       # really send, but keep tomorrow's window intact

# check the package itself, in a throwaway pipx home (never the user's real one):
PIPX_HOME=$TMP/pipx PIPX_BIN_DIR=$TMP/bin pipx install . && $TMP/bin/standup-bot --version
```

There is no linter or formatter. The version lives only in `standup_bot/__version__` (pyproject reads it); a release is that bump plus an annotated `vX.Y.Z` tag and a GitHub release. Semver applies to config keys and CLI flags.

Two ways to install, and both must keep working:
- **pipx:** `standup-bot install` writes the units with `ExecStart=<venv python> -m standup_bot`.
- **Clone:** `./install.sh` runs the same installer, which detects the source tree (`installer.source_tree()`) and writes `ExecStart=<python> <clone>/standup.py`.

The root `standup.py` is only a shim, but keep it: services installed by 1.0 run it directly. `install` always overwrites the unit files and never the config. It replaces a symlinked unit (1.0's `install.sh` symlinked the timer into the clone) instead of writing through it. User customizations belong in systemd drop-ins (`systemctl --user edit`).

**Don't run `./standup.py` without `--dry-run` or `--no-checkpoint` while testing.** A real send moves `~/.local/state/standup-bot/last_run`, and the next morning's report then loses part of its window.

## Architecture

The pipeline is **collect → render → deliver**, all in `main()`:

- **Collectors** (`collect_git`, `collect_github`, `collect_memory`, `collect_jira`) each fill a shared `Report` dataclass. Each one catches its own exceptions and appends a message to `report.errors`. One source failing must never stop the report. Keep that rule for any new source. External tools go through `run()`, which raises on a non-zero exit.
- **Render**: `render_template()` produces deterministic Telegram HTML and is always computed. `render_llm()` sends that same template text to Claude, plus the full bodies of the memory notes, through `ask_claude()`. It only runs when `LLM_ENABLED=true` **and** `report.has_activity()`. On empty days Claude is skipped on purpose, because it would invent work. If Claude fails, the template is sent with an `LLM unavailable` note.
- **Deliver**: `send_telegram()` splits messages at 4096 chars and retries up to 3 times, because the network may still be coming up after a resume. If an HTML send fails (usually bad HTML from Claude), `main()` retries as plain text.

Invariants that span several functions:

- **Time window = since the last successful send**, not "yesterday". `resolve_since()` uses `--since`, then the `last_run` checkpoint, then `previous_workday_start()`. `save_checkpoint()` runs only after Telegram confirms delivery. Day-off and pause exits return early **without** touching the checkpoint, so the next report also covers the break.
- **The timer fires every day.** The script decides what counts as a workday (`Calendar.day_off`), so that all calendar logic lives in one place. Keep the timer daily.
- **Birthday** (`send_birthday`) runs before the day-off/pause checks, at most once per year (`last_birthday` state file). Its failures are swallowed so they never block the standup.
- **Holidays**: `Calendar` combines the holidays of every country in `HOLIDAY_COUNTRIES` (any one makes it a day off). `moved_holidays()` relies on the `holidays` package's `" (observed)"` name suffix: when a holiday is moved, its original date becomes a workday again. `tests/test_calendar.py` pins real US/EC dates so that a package upgrade that renames holidays fails loudly. Run it after upgrading `holidays`. The `holidays` package names days in the process locale's language (under `C.UTF-8`, EC gives `" (observado)"`), so `Calendar` pins `language="en_US"`. Keep that, or the suffix match fails and both dates count as days off.
- **"Your work" only**: commits are filtered by `GIT_EMAILS` and by author date (so rebased commits don't come back). PRs are limited to the `GITHUB_OWNERS` orgs (passed as `gh search --owner`, so personal PRs don't use up the `--limit`), and count only if you opened, merged or closed them within the window. Reviews count only if one of your reviews was submitted within it (checked per PR through `gh api`, because `gh search --updated` only works by day). Uncommitted files count only if their mtime is within the window. Open Jira tickets are plans and never count as activity.
- **Several project dirs**: `PROJECTS_DIR` is a list. `find_repos` dedupes by resolved path, and `repo_labels` shows `parent/name` when two roots have a repo with the same name. Use the label, never `repo.name`, as a report key.
- **Claude Code memory source**: `collect_memory` runs once per root and reads `~/.claude/projects/<root encoded>` plus `<root encoded>-*` (not a bare `*`, which would also match `~/Documents2`), then `memory/*.md`. It uses only notes with `type: project` whose mtime is within the window. The project dir name is the path with every non-alphanumeric character replaced by `-`.
- **LLM providers** (`ask_llm` dispatches on `LLM_PROVIDER`): `claude-code` runs `claude -p` with its own system prompt, `--tools ""` and `--no-session-persistence`, from `~/.local/state/standup-bot/`, so no project `CLAUDE.md` leaks into the output. `anthropic` is the native Messages API (`anthropic-version` pinned in `ANTHROPIC_API_VERSION`; that version rejects `temperature`). `openai` is any Chat Completions-compatible API. All of them use stdlib `urllib` only. Anthropic's OpenAI-compatibility layer is documented as not production-ready, so Claude API keys go through `anthropic`, not `openai`. Never add a provider that can run tools (e.g. a generic "run this CLI"): the input includes text other people wrote. API providers have no default model on purpose. Only commit subjects, titles and memory text are sent, never diffs. The privacy section of the README promises this.

## Config gotchas

- Config is `KEY=VALUE` in `~/.config/standup-bot/config.env` (path override: `STANDUP_CONFIG`). Booleans are compared to the exact string `"true"`.
- Environment variables override the file only for keys listed in `CONFIG_KEYS`, so the rest of `os.environ` stays out of the config. A new config key must go in `CONFIG_KEYS`, `config.example.env` and the README's config table.
- `STATE_PATH` and `BIRTHDAY_STATE_PATH` are module-level constants. Tests isolate them with `mock.patch.object(standup, ...)` (see `tests/test_birthday.py`), and new tests that touch state should do the same, so they never write to the real `~/.local/state`.

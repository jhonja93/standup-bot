# standup-bot

Your daily standup, written for you before you wake up.

Every workday at 05:00 it looks at what you did since the last report (commits across all your local repos, GitHub PRs, uncommitted work, Claude Code project notes and open Jira tickets), asks an LLM to turn it into a short standup update and sends it to you on Telegram. The LLM is Claude through your Claude Code login by default, or any provider with an API key: the Claude API, OpenAI, Gemini, a local model with Ollama... See [LLM providers](#llm-providers).

```
Yesterday
• Shipped CSV export for reports (api + web)
• Fixed pagination on the invoices list
• Opened #128 with the new rate limiter

Today
• Address review feedback on #128
• Start PROJ-42: SSO for enterprise clients

Blockers
• PROJ-37: waiting on the client for API credentials
```

## How it works

```
collect                    render                   deliver
─────────────────────      ─────────────────────    ──────────
git log (all repos)   ┐
gh (PRs, reviews)     │    LLM (Claude Code,        Telegram
uncommitted changes   ├──▶ API, local model)   ──▶  bot
Claude Code memory    │    or plain template
Jira (acli)           ┘    if the LLM fails
```

- **One pipeline, independent stages.** Each source fails on its own: if Jira is down you still get your commits, and the error is listed at the end of the message.
- **Time window = since the last successful send**, not "yesterday". Monday's report covers Friday through Sunday, and a failed day is picked up by the next run. The checkpoint only moves after Telegram confirms delivery.
- **Workdays only.** The timer fires every day, and the script skips weekends and the public holidays of any country in `HOLIDAY_COUNTRIES`. Keeping that decision in the script, not the timer, keeps all the calendar logic in one place. The report after a day off covers the day off too.
- **Birthday greeting.** On `BIRTHDAY` you get a greeting written by the LLM (if `LLM_ENABLED`), even on weekends, holidays and pauses, at most once per year.
- **Moved holidays.** Countries like Ecuador move holidays (Saturday → Friday, Sunday → Monday, Tuesday → Monday, Wednesday/Thursday → Friday). The [`holidays`](https://github.com/vacanza/holidays) package knows these rules; the original date counts as a workday again. Holidays moved by a one-off decree go in `EXTRA_DAYS_OFF` / `EXTRA_WORKDAYS`.
- **Survives a sleeping PC.** If the machine is off or suspended at 05:00, the report runs as soon as it's back.
- **Honest on empty days.** If you did nothing in the window (vacation, a day of meetings), the report says *no recorded activity* and lists your open tickets. The LLM is skipped on those days, because with nothing to summarize it would fill the gap with plausible but invented work. Open tickets are plans, so they never count as work done.
- **Your actions, not your PRs' activity.** A PR counts only if you opened, merged or closed it within the window, and a review only if you submitted it then. Someone commenting on your PR doesn't make it your work.
- **Low noise.** Only your commits (matched by author email), no stashes, no release PRs titled `develop`/`main`, and only uncommitted files touched within the window.

## Requirements

- Linux with systemd
- Python 3.9+ and [`pipx`](https://pipx.pypa.io/) (`sudo dnf install pipx` or `sudo apt install pipx`)
- `git`
- Optional:
  - [`gh`](https://cli.github.com/), logged in, for PRs and reviews
  - [`acli`](https://developer.atlassian.com/cloud/acli/), logged in, for Jira tickets
  - [Claude Code](https://claude.com/claude-code), logged in, for its project memory notes and, by default, the written summary. Any other [LLM provider](#llm-providers) works for the summary.

Each optional source can be turned off in the config.

## Setup

1. **Create a Telegram bot.** Message [@BotFather](https://t.me/BotFather), send `/newbot` and copy the token.

2. **Install.**

   ```bash
   pipx install git+https://github.com/jhonja93/standup-bot.git@v1.2.0
   standup-bot install
   ```

   pipx installs the bot and its dependencies (such as [`holidays`](https://github.com/vacanza/holidays)) in their own virtualenv. `standup-bot install` creates `~/.config/standup-bot/config.env` (mode `600`, never overwritten), installs the systemd user timer and enables lingering so the timer runs even when you're not logged in.

   Install from the git URL, not by name: the `standup-bot` package on PyPI is a different project.

   **From a clone instead:** `git clone` the repo and run `./install.sh`. The timer then runs the clone's `standup.py` with the system Python, and `holidays` must come from your distro (`python3-holidays`) or `pip install --user holidays`. Without it, only weekends are skipped and the report says so.

3. **Configure.** Put your bot token in `~/.config/standup-bot/config.env`, then send any message to your bot and get your chat id:

   ```bash
   curl -s "https://api.telegram.org/bot<TOKEN>/getUpdates" | grep -o '"chat":{"id":[0-9]*'
   ```

   Set `TELEGRAM_CHAT_ID`, `PROJECTS_DIR` (one or more folders) and `GIT_EMAILS` (every email you commit with).

4. **Test it.**

   ```bash
   standup-bot --dry-run --force               # print the report, send nothing
   standup-bot --force --no-checkpoint         # send it, but keep tomorrow's window intact
   ```

**Upgrade** to a newer release with `pipx install --force git+https://github.com/jhonja93/standup-bot.git@vX.Y.Z`. Run `standup-bot install` again only if the release notes say so: it rewrites the units but keeps your config.

**Upgrading a clone install from 1.0:** after `git pull`, run `./install.sh` again (or switch to pipx). 1.0 linked the timer to `systemd/standup-bot.timer`, which moved into the package.

## Configuration

`~/.config/standup-bot/config.env` (override the path with `STANDUP_CONFIG`). Environment variables take precedence over the file.

| Key | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | — | Bot token from @BotFather. |
| `TELEGRAM_CHAT_ID` | — | Chat that receives the report. |
| `HOLIDAY_COUNTRIES` | — | Comma-separated ISO country codes, e.g. `US,EC`. A holiday in any of them is a day off. |
| `EXTRA_DAYS_OFF` | — | Comma-separated `YYYY-MM-DD` dates to skip: holidays moved by decree, company days off. |
| `EXTRA_WORKDAYS` | — | Comma-separated `YYYY-MM-DD` dates to run on even if they are holidays. |
| `BIRTHDAY` | — | `MM-DD`. Sends a greeting that day, whatever the day. Feb 29 is celebrated on Feb 28 in common years. |
| `BIRTHDAY_MESSAGE` | a short greeting | Fixed greeting, used when the LLM is disabled or fails. Telegram HTML on one line, `\n` for line breaks. |
| `PAUSE_UNTIL` | — | Skip reports through this date (inclusive), e.g. `2026-12-31` for a vacation. |
| `PROJECTS_DIR` | `~/Documents` | Comma-separated folders whose direct subfolders are git repos, e.g. `~/work,~/clients`. A repo name found in two folders is shown as `folder/repo`. Also selects which Claude Code memories are read. |
| `GIT_EMAILS` | — | Comma-separated author emails to include. |
| `EXCLUDE_REPOS` | — | Comma-separated folder names to skip (forks, vendored code). |
| `GITHUB_ENABLED` | `true` | Include your PRs and the PRs you reviewed. |
| `GH_BIN` | `gh` from `PATH` | Path to the GitHub CLI. Set it if systemd's `PATH` doesn't include it. |
| `GITHUB_OWNERS` | all | Comma-separated GitHub users/orgs, e.g. `my-company`. Only PRs in their repos count, so personal projects stay out of a work standup. |
| `MEMORY_ENABLED` | `true` | Include Claude Code memories of type `project` updated in the window. |
| `JIRA_ENABLED` | `true` | Include your open Jira tickets. |
| `ACLI_BIN` | `~/.local/bin/acli` | Path to the Atlassian CLI. |
| `JIRA_JQL` | your open tickets | JQL for the "Today" section. Narrow it (e.g. only In Progress) for a shorter list. |
| `LLM_ENABLED` | `false` | Let an LLM write the summary instead of the plain template. |
| `LLM_PROVIDER` | `claude-code` | `claude-code`, `anthropic` or `openai` (any OpenAI-compatible API). See [LLM providers](#llm-providers). |
| `LLM_MODEL` | — | Model id. Required for `anthropic` and `openai`. For `claude-code` it's optional (e.g. `sonnet`; default: your account's). `CLAUDE_MODEL`, its name before 1.2, still works. |
| `LLM_API_KEY` | — | API key for `anthropic` (required) or `openai` (optional: local servers need none). |
| `LLM_API_URL` | the provider's | Base URL. For `openai`: `https://api.openai.com/v1` by default, or any compatible server. |
| `CLAUDE_BIN` | `~/.local/bin/claude` | Path to the Claude Code CLI (`claude-code` provider). |

## Usage

```
standup-bot [run|install|uninstall] [--dry-run] [--force] [--no-checkpoint] [--no-llm] [--since ISO_DATE] [--version]
```

`run` is the default. From a clone, `./standup.py` takes the same arguments.

| Flag | Effect |
|---|---|
| `--dry-run` | Print the message instead of sending it. Does not move the checkpoint. |
| `--force` | Run even on a weekend, holiday or pause. |
| `--no-checkpoint` | Send, but don't move the time window. Use it for manual tests. |
| `--no-llm` | Use the plain template even if `LLM_ENABLED=true`. |
| `--since` | Override the window start, e.g. `--since 2026-10-10T00:00`. |

To change the time, run `systemctl --user edit standup-bot.timer` and add:

```ini
[Timer]
OnCalendar=
OnCalendar=*-*-* 06:30
```

The empty `OnCalendar=` clears the default 05:00. This override lives in `standup-bot.timer.d/`, so `standup-bot install` doesn't undo it. Keep it daily: which days get a report is decided by the script.

## LLM providers

Set `LLM_ENABLED=true` and pick one in `config.env`:

```ini
# Claude through your Claude Code login (default): no API key
LLM_PROVIDER=claude-code
LLM_MODEL=sonnet                     # optional

# Claude API with an API key (console.anthropic.com)
LLM_PROVIDER=anthropic
LLM_MODEL=<model id>
LLM_API_KEY=sk-ant-...

# OpenAI
LLM_PROVIDER=openai
LLM_MODEL=<model id>
LLM_API_KEY=sk-...

# Any other OpenAI-compatible API: same provider, its URL and key
LLM_PROVIDER=openai
LLM_API_URL=https://generativelanguage.googleapis.com/v1beta/openai   # Gemini
#           https://api.groq.com/openai/v1 · https://openrouter.ai/api/v1
LLM_MODEL=<model id>
LLM_API_KEY=...

# A local model (Ollama, LM Studio, vLLM...): nothing leaves your machine
LLM_PROVIDER=openai
LLM_API_URL=http://localhost:11434/v1    # Ollama; LM Studio is http://localhost:1234/v1
LLM_MODEL=<a model you pulled>
```

There's no default model for the API providers: a model id hardcoded in the bot would eventually be retired. Check the provider's list.

Only LLMs that can't act are supported: Claude Code runs with its tools turned off, and an API call can only return text. The input includes text other people wrote (PR titles), so a model that could run commands on your machine would be a risk. That's why there is no "run any CLI" provider.

## Privacy

With `LLM_ENABLED=true`, the following is sent to the LLM provider you chose: commit subjects, PR and ticket titles, and the text of your Claude Code project memories. **Diffs and source code are never sent.** With a local model, nothing leaves your machine. The report itself goes through Telegram's servers. If this runs against work repositories, check that your employer's policy allows the provider you use.

Claude Code memories can contain hostnames, IPs or env var names. The prompt tells the LLM never to copy them into the summary, but an LLM gives no hard guarantee, so read the report before sharing it.

With `claude-code`, Claude runs with its own system prompt, no tools and no session persistence, from a neutral directory, so your `CLAUDE.md` files and `claude --resume` history aren't affected.

## Troubleshooting

```bash
systemctl --user list-timers standup-bot.timer   # next scheduled run
journalctl --user -u standup-bot.service -n 50   # logs of the last runs
systemctl --user start standup-bot.service       # run now (moves the checkpoint)
cat ~/.local/state/standup-bot/last_run          # current window start
```

- **No report arrived:** check the journal. A missing token or chat id, or an expired `gh`/`acli`/`claude` login or API key, shows up there.
- **Report looks like a raw list:** the LLM failed or is disabled. The message ends with `LLM unavailable: …` when it failed.
- **Missing commits:** check that the author email is in `GIT_EMAILS` (`git log --format='%ae' | sort -u`). Commits made on another machine only show up after a `git fetch`.

## Tests

```bash
python3 -m unittest discover tests
```

The calendar tests pin known US and Ecuador dates, including moved holidays. Run them after upgrading the `holidays` package: if it changes how moved holidays are named, they fail instead of the bot silently skipping workdays.

## Uninstall

```bash
standup-bot uninstall                              # removes the timer and service
rm -r ~/.config/standup-bot ~/.local/state/standup-bot   # config and state, if you don't need them
pipx uninstall standup-bot
```

## License

[MIT](LICENSE)

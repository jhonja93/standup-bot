"""`standup-bot install` / `uninstall`: the systemd user units and the config file."""

from __future__ import annotations

import os
import subprocess
import sys
from importlib import resources
from pathlib import Path

UNITS_DIR = Path("~/.config/systemd/user").expanduser()
SERVICE, TIMER = "standup-bot.service", "standup-bot.timer"


def source_tree() -> Path | None:
    """The clone's root when running from a git checkout instead of an installed package."""
    root = Path(__file__).resolve().parent.parent
    return root if (root / "pyproject.toml").exists() and (root / "standup.py").exists() else None


def exec_start() -> str:
    """What the service runs: this same Python, so it works from pipx's venv or from a clone."""
    root = source_tree()
    args = [sys.executable, str(root / "standup.py")] if root else [sys.executable, "-m", "standup_bot"]
    return " ".join(f'"{a}"' if any(c.isspace() for c in a) else a for a in args)


def systemctl(*args: str, check: bool = True) -> None:
    subprocess.run(["systemctl", "--user", *args], check=check)


def install() -> int:
    from .cli import CONFIG_PATH

    package = resources.files("standup_bot")
    if not CONFIG_PATH.exists():
        CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
        CONFIG_PATH.touch(mode=0o600)  # it holds the bot token: never readable by others, not even briefly
        CONFIG_PATH.write_text(package.joinpath("config.example.env").read_text())
        print(f"Config created at {CONFIG_PATH}: add TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.")

    UNITS_DIR.mkdir(parents=True, exist_ok=True)
    for name in (SERVICE, TIMER):
        text = package.joinpath("systemd").joinpath(name).read_text().replace("@EXEC_START@", exec_start())
        target = UNITS_DIR / name
        if target.is_symlink():  # install.sh before 1.1 linked the timer into the clone
            target.unlink()
        target.write_text(text)
    systemctl("daemon-reload")
    systemctl("enable", "--now", TIMER)

    # Let user timers run even when you're not logged in.
    linger = subprocess.run(["loginctl", "enable-linger", os.environ.get("USER", "")])
    if linger.returncode != 0:
        print("warning: could not enable lingering; the timer only runs while you're logged in", file=sys.stderr)
    systemctl("list-timers", TIMER, check=False)
    return 0


def uninstall() -> int:
    from .cli import CONFIG_PATH, STATE_PATH

    systemctl("disable", "--now", TIMER, check=False)
    for name in (SERVICE, TIMER):
        (UNITS_DIR / name).unlink(missing_ok=True)
    systemctl("daemon-reload")
    print(f"Timer removed. Kept your config ({CONFIG_PATH}) and state ({STATE_PATH.parent}); "
          "delete them by hand if you don't need them.")
    return 0

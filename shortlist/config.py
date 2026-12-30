"""Settings from config.toml. Everything has a default except the path of the list."""
import os
import re
import tomllib
from datetime import date, time, timedelta
from pathlib import Path
from types import SimpleNamespace

HOME = Path.home() / ".shortlist" / "config.toml"
WEEKDAYS = "Mon Tue Wed Thu Fri Sat Sun".split()
DEFAULTS = {
    "list": "tasks.md", "archive": "archive.md", "state": "state.json", "log": "log.jsonl",
    "day_starts": "05:00", "show": 3, "quick_first": 2, "hide_callers": True,
    "holidays": [], "week": {}, "dates": {},
    # what the tables and their columns are called in the list
    "headings": {"dated": "Dated", "rolling": "Rolling", "undated": "No date", "habits": "Habits", "calls": "Calls"},
    "columns": {"when": "When", "task": "Task", "next": "Next action", "not_on": "Not on", "tags": "Tags",
                "habit": "Habit", "on": "On", "who": "Who", "number": "Number", "reachable": "Reachable"},
    "theme": "system",
    "colors": {"dark": {"background": "#17141c", "card": "#221d2a", "text": "#f4eef6", "dim": "#9d92a8",
                        "accent": "#f7a8c9", "second": "#8fd3f4"},
               "light": {"background": "#f1ebf4", "card": "#ffffff", "text": "#2a2331", "dim": "#6f6479",
                         "accent": "#b8336a", "second": "#1f6b91"}},
}


class ConfigError(Exception):
    """Something in config.toml or the list that the user has to fix; shown without a traceback."""


def find(path=None):
    """--config, then the environment variable SHORTLIST_CONFIG, then ~/.shortlist/config.toml."""
    return Path(path or os.environ.get("SHORTLIST_CONFIG") or HOME).expanduser().resolve()


def days(text):
    """Every day in "2027-01-31" or "2027-02-01 to 2027-02-12"."""
    first, *last = (date.fromisoformat(part.strip()) for part in text.split(" to "))
    count = ((last or [first])[0] - first).days + 1
    if len(last) > 1 or count < 1:
        raise ValueError
    return [first + timedelta(n) for n in range(count)]


def load(path=None):
    path = find(path)
    try:
        given = tomllib.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise ConfigError(f"No settings at {path}. Create them with: shortlist init FOLDER") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as error:
        raise ConfigError(f"{path}: {error}. In paths, use / instead of \\.") from None
    if unknown := given.keys() - DEFAULTS.keys():
        raise ConfigError(f"{path}: unknown setting {', '.join(sorted(unknown))}")
    settings = DEFAULTS | given
    for name in ("headings", "columns"):  # these are filled up; the other tables replace the default
        settings[name] = DEFAULTS[name] | settings[name]
    if settings["theme"] not in ("system", "light", "dark"):
        raise ConfigError(f'{path}: theme is "system", "light" or "dark"')
    if not all(name in DEFAULTS["colors"] and isinstance(colors, dict) for name, colors in settings["colors"].items()):
        raise ConfigError(f"{path}: colors go under [colors.light] or [colors.dark]")
    settings["colors"] = {name: colors | settings["colors"].get(name, {}) for name, colors in DEFAULTS["colors"].items()}
    for name in ("list", "archive", "state", "log"):
        settings[name] = path.parent / Path(settings[name]).expanduser() if settings[name] else None
    try:
        settings["day_starts"] = time.fromisoformat(settings["day_starts"])
        spans = sorted(settings["dates"].items(), key=lambda item: " to " not in item[0])  # single days last, so they win
        settings["dates"] = {day: label for text, label in spans for day in days(text)}
        settings["holidays"] = {re.fullmatch(r"(\d\d\d\d-)?\d\d-\d\d", day)[0] for day in settings["holidays"]}
    except (TypeError, ValueError):
        raise ConfigError(f'{path}: times look like "05:00", dates like "2027-01-31" or "2027-02-01 to 2027-02-12", holidays like "12-25"') from None
    if wrong := settings["week"].keys() - set(WEEKDAYS):
        raise ConfigError(f"{path}: unknown day {', '.join(sorted(wrong))} under [week]; use {', '.join(WEEKDAYS)}")
    return SimpleNamespace(path=path, **settings)

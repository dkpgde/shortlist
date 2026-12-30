"""The commands. Without one, the window opens."""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from . import config
from .config import ConfigError
from .guide import guide, install_skill
from .message import STYLES, as_json, message
from .tracker import MONTHS, Tracker

EXAMPLE = Path(__file__).with_name("example")


def init(path, folder):
    """Put an example list into the folder and the settings next to the other settings."""
    folder, path = Path(folder).expanduser().resolve(), config.find(path)
    tasks = folder / "tasks.md"
    if path.exists():
        raise ConfigError(f"There are already settings at {path}")
    folder.mkdir(parents=True, exist_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not tasks.exists():  # never over an existing list
        text = (EXAMPLE / "tasks.md").read_text(encoding="utf-8")
        for name, days in (("{today}", 0), ("{tomorrow}", 1)):
            day = date.today() + timedelta(days=days)
            text = text.replace(name, f"{MONTHS[day.month - 1]} {day.day}")
        tasks.write_text(text, encoding="utf-8")
    text = (EXAMPLE / "config.toml").read_text(encoding="utf-8")
    for name in ("tasks.md", "archive.md"):
        text = text.replace(f'"{name}"', json.dumps((folder / name).as_posix(), ensure_ascii=False))
    path.write_text(text, encoding="utf-8")
    print(f"List:     {tasks}\nSettings: {path}\n\nOpen the window with: shortlist\n"
          f"So that your agent knows about it, run: shortlist skill\n"
          f"If your agent has no skills, add this line to its AGENTS.md or CLAUDE.md:\n\n"
          f"My tasks are in {tasks.as_posix()}. Run `shortlist guide` before working with them.")


def main():
    for stream in (sys.stdout, sys.stderr):
        if stream:  # None under pythonw
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(prog="shortlist", description="A small task window on top of one markdown file.")
    parser.add_argument("--config", help="settings file (default: $SHORTLIST_CONFIG or ~/.shortlist/config.toml)")
    commands = parser.add_subparsers(dest="command", metavar="command")
    add = lambda name, text: commands.add_parser(name, help=text, description=text)
    add("window", "open the window (default)")
    add("init", "create an example list and the settings").add_argument("folder")
    add("check", "find rows in the list that would be ignored or misread")
    add("archive", "move tasks that were marked done in the file to the archive")
    for name, text in (("done", "tick a task, which moves it to the archive"), ("undo", "take back a tick of today")):
        add(name, text).add_argument("task", help="its id (from message --json) or exact name")
    sub = add("postpone", "move a task to the next day it can be done; its date in the file stays")
    sub.add_argument("task", help="its id (from message --json) or exact name")
    sub.add_argument("--undo", action="store_true", help="take that back")
    sub = add("message", "print the list as a chat message")
    sub.add_argument("--tomorrow", action="store_true")
    sub.add_argument("--style", choices=STYLES, default="text")
    sub.add_argument("--json", action="store_true", help="with the ids of the tasks, for buttons")
    add("guide", "print the guide for AI agents")
    add("skill", "add a skill to Claude Code and Codex, so they find the guide").add_argument("folder", nargs="?", help="skills folder of another agent")
    sub = add("shortcut", "Windows: add Shortlist to the Start menu")
    sub.add_argument("--login", action="store_true", help="also start it at login")
    given = parser.parse_args()
    try:
        if given.command == "init":
            return init(given.config, given.folder)
        if given.command == "guide":
            return print(guide(given.config))
        if given.command == "skill":
            return print("\n".join(map(str, install_skill(given.folder))))
        tracker = Tracker(given.config)
        if given.command == "check":
            problems = tracker.check()
            print("\n".join(problems) or "No problems found.")
            return 1 if problems else 0
        if given.command == "archive":
            print("\n".join(tracker.archive()) or "Nothing is marked done.")
        elif given.command in ("done", "undo"):
            print((tracker.tick if given.command == "done" else tracker.undo)(given.task).title)
        elif given.command == "postpone":
            print(tracker.postpone(given.task, given.undo))
        elif given.command == "message":
            text = (json.dumps(as_json(given.tomorrow, given.style, tracker), ensure_ascii=False, indent=1) if given.json
                    else message(given.tomorrow, given.style, tracker)[0])
            print(text)
        elif given.command == "shortcut":
            from .shortcut import create
            create(tracker.config.path, given.login)
        else:
            from .window import run
            run(given.config)
    except ConfigError as error:
        print(error, file=sys.stderr)
        if sys.stderr is None:  # started from the Start menu, where nobody sees the text
            from tkinter import messagebox
            messagebox.showerror("Shortlist", str(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())

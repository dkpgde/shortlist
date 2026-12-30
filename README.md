<img src="docs/images/icon.png" alt="" width="64">

# Shortlist

A small task window on top of one markdown file, which you and your AI agent both keep up to date.

Tell your agent "remind me to renew the train pass tomorrow" and it adds a row to the file. The window shows what is due, three tasks at a time, each with its next step.

<img src="docs/images/window.png" alt="The window with today's tasks, habits and the next call, and tomorrow beside it" width="640">

- **One markdown file, wherever you want it.** Tasks, dates and priorities are all in it, and ticked tasks move to an archive next to it. Edit it in the window, in any editor, or let your agent do it.
- **Made for agents.** A small skill leads your agent to `shortlist guide`, which explains the list, the commands and setting up. `shortlist check` tells it which rows would be misread.
- **Short on purpose.** Three tasks, each with one concrete step. No scores, streaks or overdue counts.
- **Tasks without a date still come up.** They get your next free day, and move on by themselves when you don't get to them.
- **Ready for your chat bot.** One command turns the list into a message for Telegram, Discord or anything else.
- **Lightweight.** Python's standard library only. No account, server or database.

> **Early version.** The window is tested on Windows 11 only. The commands and the message don't depend on Windows, but haven't been tried elsewhere either.

## Install

You need Python 3.11 or newer.

```powershell
pip install git+https://github.com/dkpgde/shortlist
shortlist init C:/Users/you/Documents/tasks
```

This puts an example `tasks.md` into that folder and the settings into `~/.shortlist/config.toml`. If there is already a `tasks.md`, it's left as it is.

Then open the window, or add it to the Start menu and to the programs started at login:

```powershell
shortlist
shortlist shortcut --login
```

### Your agent

```powershell
shortlist skill
```

This adds a skill to Claude Code and Codex, if you have them. For another agent, name its skills folder: `shortlist skill FOLDER`. The skill only says when to run `shortlist guide`, so it stays right after an update. Without skills, add the line that `init` prints to your agent's `AGENTS.md` or `CLAUDE.md`.

Then tell your agent: "Set up Shortlist with me and put my tasks into it."

## The list

```markdown
## Dated

| When | Task | Next action | Tags |
|---|---|---|---|
| Jan 12 | Write the report for March | Open last month's report and copy its outline. | high |
| Jan 13, 10:15 | Dentist | Leave at 09:45. | |

## Rolling

| Task | Next action | Not on | Tags |
|---|---|---|---|
| Take back the empty bottles | Put the bottles in a bag by the door. | Sundays, holidays | quick |
```

| Table | What it's for |
|---|---|
| Dated | Tasks for a day. `Jan 12`, `2027-01-12`, or with a time for an appointment. With `each month` after the date, a tick moves the task to the next month |
| Rolling | Tasks for whenever there's time. `Not on` keeps one back when it can't be done: `Sundays, holidays, before 07:00, after 19:00` |
| No date | Everything else. Only shown under All |
| Habits | What comes back every day or on some weekdays. The tag `count` counts instead of ticking |
| Calls | One number at a time, only while someone can be reached |

Only the first sentence of "Next action" is shown, so links and background can follow after it. The tags are `quick`, `high` and `low`; an agent without the command can mark a task with `done` and the time. Leave out the tables you don't need. Other text, tables and columns in the file are left alone.

## The window

- **Click** a task to tick it. Its row moves to the archive right away. It stays visible under Today until the day is over, and another click puts it back.
- **Right-click** it to edit it, postpone it to the next day, change its priority or mark it as quick. Postponing skips the days under `Not on` and leaves the date in the file alone. **+** adds one.
- **Drag** it to change the order. Under Today or Tomorrow that counts for the day; under All it moves the row in the file and stays.
- **All** shows the whole list.
- 📌 keeps the window above others, ▴ shrinks it to one line. Drag it by its top edge.

<img src="docs/images/all.png" alt="The whole list, with a task being dragged to another place" width="320">

### The automatic order

1. Appointments, then high priority
2. Two quick tasks
3. One bigger task, so it's among the first three on most days
4. The task that has waited longest
5. The rest, low priority last

This is an opinion, not science. `quick_first` changes how many quick tasks come first, and your own order always wins. If you drag a task under All, the ones it passes keep the order they have there too.

Rolling tasks, marked ↻, fill the places under Today that nothing due takes up, on any day, and stay below what is due unless they have high priority. The others get the next days with nothing under `[week]` or `[dates]` in the settings and at most one bigger task or two quick ones due, one a day.

## Settings

Everything is in `~/.shortlist/config.toml`, with comments: where the list, archive and log are, your work days, vacations and holidays, how many tasks are shown, when a day starts, and the colors. The window is light or dark like your Windows apps; `theme = "light"` or `"dark"` keeps it one way. If your list already has other headings or column names, enter them there instead of changing the list.

For a second list, use a second settings file: `shortlist --config other.toml`, or the environment variable `SHORTLIST_CONFIG`.

## Commands

| Command | |
|---|---|
| `shortlist` | Open the window, or bring it to the front |
| `shortlist check` | Find rows that would be ignored or misread |
| `shortlist done "Dentist"` | Tick a task, which moves it to the archive. `undo` puts it back until the day is over |
| `shortlist postpone "Renew the train pass"` | Move a task to the next day it can be done. `--undo` takes that back |
| `shortlist archive` | Move tasks marked `done` in the file to the archive |
| `shortlist message` | Print the list as a chat message |
| `shortlist guide` | Print the guide for AI agents |
| `shortlist skill` | Add the skill to Claude Code and Codex |
| `shortlist shortcut` | Add it to the Start menu (Windows) |

## Your own bot

Shortlist writes the message, your bot sends it.

```powershell
shortlist message --style html
shortlist message --tomorrow --json
```

The styles are `text`, `html` (Telegram) and `markdown` (Discord). `--json` adds the id of every task in the message, for buttons; `shortlist done ID` ticks it and `shortlist postpone ID` moves it to its `next_day`. In Python:

```python
from shortlist.message import message
from shortlist.tracker import Tracker

text, tasks = message(style="html")
buttons = [(task.title, task.id) for task in tasks]

Tracker(source="bot").tick(task_id)  # when one is pressed
```

Calls are in the message with the name, even if the window hides it.

## Good to know

- The window writes to the list. It reads the file again before every change and only replaces the rows concerned, but there's no undo for a deleted task; its row is still in the log. Keep the folder in git or a synced drive if that matters to you.
- The first priority or "quick" in a table without a "Tags" column adds that column.
- If your agent renames a task, a place you gave it by hand is forgotten.
- Today's habits and ticks, your order and the window's place are in `state.json`; every tick with its time is in `log.jsonl`. Both are next to the settings and stay on your computer. `log = ""` turns the log off.

## Uninstall

Delete the Start menu entry (and the one in the Startup folder), run `pip uninstall shortlist-tasks`, and delete `~/.shortlist` and the folder `shortlist` in your agent's skills folder (`~/.claude/skills`, `~/.codex/skills`). Your list stays where it is.

## License

[MIT](LICENSE)

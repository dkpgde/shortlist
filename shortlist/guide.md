# Shortlist: guide for agents

{where}

The user sees this list as a small window: three tasks at a time, each with only the first sentence of its "Next action". That sentence decides whether a task gets started, so make it one small step they can do right away: "Put the three books by the door", not "Library".

## Set up

Needed if there are no settings yet, or the list still has the example tasks.

1. No settings: ask which folder the list should be in, then run `shortlist init FOLDER`.
2. Replace the example rows with the user's own tasks, habits and calls, as under "Move tasks in".
3. Ask which weekdays are taken, by work for example, and which holidays apply. Enter them under `[week]`, `[dates]` (a vacation is one line, `"2027-02-01 to 2027-02-12" = ""`) and `holidays` in the settings: rolling tasks are planned for free days.
4. Offer the rest, and do what the user agrees to: `shortlist skill` (so agents find this guide by themselves) and, on Windows, `shortlist shortcut --login` (Start menu, and start at login).
5. Open the window with `shortlist`. The command runs until the window is closed, so start it in the background.

Set up is done when `shortlist check` finds no problems and `shortlist message` shows the user's own tasks.

## Move tasks in

- **From notes, a chat or another app:** write one row per task and leave the source as it is.
- **From a markdown file that already has tables like these:** set `list` in the settings to that file, and enter its names under `[headings]` and `[columns]`. Its other text and columns stay untouched.

Give a task a date only if it has one. What can be done on any free day goes under Rolling, and what is waiting for something else under No date. Compare with the source at the end: every open task has a row, or the user knows which ones you left out.

## The tables

These notes are also at the top of a list made by `shortlist init`. Tables and columns may have other names in this list; the settings say which.

{notes}

## Every day

- **Before each change, read the file again.** The window writes to it too. Change only the rows concerned.
- **"What's due?"** Run `shortlist message`, or `shortlist message --tomorrow`. It has the same order as the window; the file doesn't.
- **"Tomorrow", "Friday":** write the date itself. A day starts at `day_starts` in the settings (05:00 by default), so at 2 in the morning "today" is still the day before.
- **"It's done":** run `shortlist done "Task"` with the exact name. If something follows from it, add that as a new row.
- **"Not today":** `shortlist postpone "Task"` moves it to the next day it can be done and leaves its date alone; `--undo` takes that back. For another day, change the date.
- **"I'm not doing that any more":** delete the row. The archive is for finished tasks.
- **Same task, new name:** the place the user dragged it to is lost, so rename only when it helps.
- **Habits and calls** are ticked in the window. You can change their rows, but there is no command to tick them. `state.json` belongs to the window.

A change is done when `shortlist check` finds no problems, or only ones that were there before. Tell those to the user.

## Settings

The comments in the settings file explain every setting. In paths, use `/`. The window reads the settings when it starts, so ask the user to close and reopen it after a change.

## A chat bot

`shortlist message --style html --json` prints the text and the id of every task in it, for buttons; `shortlist done ID` ticks one and `shortlist postpone ID` moves it to its `next_day` (null if it can't be postponed). Styles: `text`, `html` (Telegram), `markdown` (Discord). Sending is up to the user's bot. From Python, see the top of `shortlist/message.py`.

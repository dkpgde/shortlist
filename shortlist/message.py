"""Turns the list into a message for any chat bot. Sending it is up to your bot.

    from shortlist.message import message
    text, tasks = message()                       # plain text, and the tasks in it
    text, tasks = message(style="html")           # "text", "markdown" (Discord) or "html" (Telegram)
    text, tasks = message(tomorrow=True)

Each task has an id for a button; Tracker(source="bot").tick(id) ticks it and moves it to the archive.
"""
import html
import re

from .tracker import Tracker

STYLES = {"text": (str, "{}"), "html": (lambda t: html.escape(t, quote=False), "<b>{}</b>"),
          "markdown": (lambda t: re.sub(r"([\\*_~`|>\[\]])", r"\\\1", t), "**{}**")}


def message(tomorrow=False, style="text", tracker=None):
    tracker = tracker or Tracker(source="bot")
    data = tracker.load()
    safe, bold = STYLES[style]
    title = lambda text: bold.format(safe(text))
    label = data["labels"][tomorrow]
    due = data["tomorrow" if tomorrow else "today"]
    shown = due if tomorrow else due[:tracker.config.show]

    lines = [title(("🗓 Tomorrow" if tomorrow else "📋 Today") + (f" · {label}" if label else "")), ""]
    for n, t in enumerate(shown, 1):
        lines += [f"{n}. {t.marks}{title(t.title)}" + (f" · {t.clock}" if t.clock else "")] + ([f"    {safe(t.step)}"] if t.step else [])
    if not shown:
        lines.append("Nothing planned." if tomorrow else "Nothing is due.")
    if len(due) > len(shown):
        lines.append("More is due; the next one moves up when you tick one.")
    if data["habits"] and not tomorrow:
        lines += ["", title("🔁 Habits")]
        lines += [f"{'✅' if h['value'] else '▫️'} {safe(h['name'])}{': ' + str(h['value']) if h['count'] and h['value'] else ''}" for h in data["habits"]]
    calls = data["calls_tomorrow"] if tomorrow else data["calls"][:1]
    if calls:
        lines += ["", title("📞 Calls" if tomorrow else "📞 Next call")]
        lines += [" · ".join(safe(part) for part in (c["who"], c["number"], c["hours"]) if part) for c in calls]
    return "\n".join(lines), shown


def as_json(tomorrow=False, style="text", tracker=None):
    """For bots that aren't written in Python."""
    text, tasks = message(tomorrow, style, tracker)
    return {"text": text, "tasks": [{"id": t.id, "title": t.title, "step": t.step, "when": t.when, "quick": t.quick, "priority": t.priority,
                                     "next_day": t.next_day and f"{t.next_day}"} for t in tasks]}  # next_day: where postponing puts it

"""What is due, in which order, and every change to it. The window, the commands and the message all use this."""
import calendar
import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from . import config as settings
from .config import WEEKDAYS, ConfigError
from .listfile import ListFile, Row, join, write

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
PRIORITIES = ("high", "normal", "low")
MARKS = {"high": "▲ ", "low": "▽ ", "normal": ""}
CLOCK = r"\d{1,2}:\d\d"
HOURS = rf"({CLOCK})\s*[–-]\s*({CLOCK})"
MONTH = rf"\b(?:{'|'.join(MONTHS)})[a-z]*"
DATE = rf"\b\d{{4}}-\d\d-\d\d\b|{MONTH}\.? \d{{1,2}}\b(?:,? \d{{4}}\b)?|\b\d{{1,2}}\.? {MONTH}(?: \d{{4}}\b)?"


# --- Reading cells ---

def plain(text):
    """Without markdown links, bold and code marks."""
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).replace("**", "").replace("`", "").strip()


def parse_when(when, today):
    """The day in a "When" cell, or None: 2027-01-31, Jan 31 or 31 Jan. Without a year, the one closest to now."""
    try:
        if found := re.search(r"\b(\d{4})-(\d\d)-(\d\d)\b", when):
            return date(*map(int, found.groups()))
        month = f"({'|'.join(MONTHS)})[a-z]*"
        if found := re.search(rf"\b{month}\.? (\d{{1,2}})\b(?!:)(?:,? (\d{{4}})\b)?", when, re.I):
            name, day, year = found.groups()
        elif found := re.search(rf"\b(\d{{1,2}})\.? {month}\b(?: (\d{{4}})\b)?", when, re.I):
            day, name, year = found.groups()
        else:
            return None
        number = MONTHS.index(name.capitalize()) + 1
        if year:
            return date(int(year), number, int(day))
    except ValueError:  # February 30
        return None
    near = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            near.append(date(year, number, int(day)))
        except ValueError:  # February 29
            pass
    return min(near, key=lambda d: abs((d - today).days - 90), default=None)  # rather ahead than behind


def next_month(when, due):
    """A "When" cell one month later, written the same way. The 31st becomes the last day of a shorter month."""
    year, month = due.year + due.month // 12, due.month % 12 + 1
    day = date(year, month, min(due.day, calendar.monthrange(year, month)[1]))

    def later(found):
        if re.match(r"\d{4}-", found[0]):
            return f"{day}"
        text = re.sub(r"\b\d{4}\b", f"{year}", re.sub(MONTH, MONTHS[month - 1], found[0], flags=re.I))
        return re.sub(r"\b\d{1,2}\b", f"{day.day}", text, count=1)
    return re.sub(DATE, later, when, count=1, flags=re.I)


def weekdays(text):
    """The weekdays named in a cell, as numbers: "Mon–Fri", "Sat, Sun", "Sundays", "daily"."""
    if re.search(r"\b(daily|every day)\b", text, re.I):
        return set(range(7))
    name, days = f"({'|'.join(WEEKDAYS)})[a-z]*", set()
    for first, last in re.findall(rf"\b{name}(?:\s*[–-]\s*{name})?", text, re.I):
        first = WEEKDAYS.index(first.capitalize())
        last = WEEKDAYS.index(last.capitalize()) if last else first
        days |= {(first + n) % 7 for n in range((last - first) % 7 + 1)}
    return days


@dataclass(eq=False)
class Task:
    row: object
    id: str
    title: str
    next: str
    when: str = ""
    due: date | None = None
    tags: list = field(default_factory=list)
    later: date | None = None  # the day it was postponed to
    next_day: date | None = None  # where postponing would put it

    @property
    def kind(self):
        return self.row.kind

    @property
    def step(self):
        """The first sentence of "Next action"."""
        return re.split(r"(?<=[a-z0-9)][.!?])\s", plain(self.next))[0]

    @property
    def quick(self):
        return "quick" in self.tags

    @property
    def priority(self):
        return "high" if "high" in self.tags else "low" if "low" in self.tags else "normal"

    @property
    def marks(self):
        """What stands before the title: ↻ if it's only there because there's time, and the priority."""
        return "↻ " * (self.kind == "rolling") + MARKS[self.priority]

    @property
    def done(self):
        """When it was ticked: "2027-01-31 18:20". None if it's open."""
        return next((t[5:] or "?" for t in self.tags if re.match(r"done\b", t)), None)

    @property
    def clock(self):
        found = re.search(CLOCK, self.when)
        return found[0].zfill(5) if found else ""


def day_name(day):
    return f"{MONTHS[day.month - 1]} {day.day}"


def task_id(title):
    return hashlib.md5(title.encode()).hexdigest()[:8]


def split_tags(text):
    return [t.strip() if t.strip().lower().startswith("done ") else t.strip().lower() for t in text.split(",") if t.strip()]


def arrange(tasks, day, quick_first):
    """The automatic order of one day. The README explains it."""
    fixed = sorted((t for t in tasks if t.clock and t.due == day), key=lambda t: t.clock)
    spare = sorted((t for t in tasks if t.kind == "rolling" and t.priority != "high"), key=lambda t: t.priority == "low")  # never before what is due
    others = sorted((t for t in tasks if t not in fixed + spare), key=lambda t: (t.due != day, t.due))  # today's first, in the order of the file
    high, rest, low = ([t for t in others if t.priority == p] for p in PRIORITIES)
    start = [t for t in rest if t.quick][:quick_first] + [t for t in rest if not t.quick][:1]
    start += sorted((t for t in rest if t.due < day and t not in start), key=lambda t: t.due)[:1]  # waiting longest
    return fixed + high + start + [t for t in rest if t not in start] + low + spare


def by_hand(tasks, order):
    """Put the tasks that were moved by hand in that order; the others keep their places."""
    moved = iter(sorted((t for t in tasks if t.id in order), key=lambda t: order.index(t.id)))
    return [next(moved) if t.id in order else t for t in tasks]


class Tracker:
    def __init__(self, path=None, source="command"):
        self.config, self.source = settings.load(path), source

    # --- Days ---

    def today(self):
        start = self.config.day_starts
        return (datetime.now() - timedelta(hours=start.hour, minutes=start.minute)).date()

    def holiday(self, day):
        return f"{day:%m-%d}" in self.config.holidays or f"{day}" in self.config.holidays

    def label(self, day):
        """What the day is taken up by, from [dates] and [week]. Empty on a free day."""
        if day in self.config.dates:
            return self.config.dates[day]
        return "" if self.holiday(day) else self.config.week.get(WEEKDAYS[day.weekday()], "")

    def on(self, text, day):
        """Whether a cell like "Sundays, holidays" covers the day."""
        return day.weekday() in weekdays(text) or "holiday" in text.lower() and self.holiday(day)

    def hours(self, reachable, day):
        """The opening hours on that day, e.g. "09:00–12:00". Empty if closed, or over for today."""
        found = []
        for part in reachable.split(";"):
            if day.weekday() in weekdays(part) and not self.holiday(day):
                found += [(a.zfill(5), b.zfill(5)) for a, b in re.findall(HOURS, part)]
        if day == date.today():
            found = [f for f in found if f[1] > f"{datetime.now():%H:%M}"]
        return ", ".join("–".join(f) for f in found)

    # --- The list ---

    def file(self):
        return ListFile(self.config.list, self.config.headings, self.config.columns)

    def tasks(self, file):
        found, seen = [], {}
        for kind in ("dated", "rolling", "undated"):
            for row in file.rows(kind):
                title = plain(row.get("task"))
                seen[title] = seen.get(title, 0) + 1
                found.append(self.task(row, task_id(title if seen[title] == 1 else f"{title} {seen[title]}")))
        return found

    def task(self, row, key, done=None):
        when = row.get("when") if row.kind == "dated" else ""
        tags = split_tags(row.get("tags")) + ([f"done {done}"] if done else [])
        return Task(row, key, plain(row.get("task")), row.get("next"), when, parse_when(when, self.today()), tags)

    def closed(self, text, day):
        """Whether a "Not on" cell like "Sundays, holidays, before 07:00, after 19:00" rules out the day, or for today this moment."""
        times = {word.lower(): clock.zfill(5) for word, clock in re.findall(rf"\b(before|after) ({CLOCK})", text, re.I)}
        now = f"{datetime.now():%H:%M}"
        return self.on(text, day) or bool(times) and day == self.today() and not (
            times.get("before", f"{self.config.day_starts:%H:%M}") <= now < times.get("after", "24:00"))

    def roll(self, rolling, dated, order):
        """Fill the free places under Today with rolling tasks, on any day. The others get the next free days, one a day.
        Nothing is saved, so what isn't done moves on by itself."""
        day = self.today()
        load, taken = {}, set()
        for t in dated:
            if t.due and not t.done:
                load[t.due] = load.get(t.due, 0) + (1 if t.quick else 2)
        places = self.config.show - sum(1 for t in dated if t.due and t.due <= day and not t.done)
        open_ones = sorted((t for t in rolling if not t.done), key=lambda t: PRIORITIES.index(t.priority))
        for t in sorted(by_hand(open_ones, order), key=lambda t: not t.later):  # postponed ones have their day already
            for d in ((t.later or day) + timedelta(days=n) for n in range(120)):
                # a later day is free with no label, and at most one bigger task or two quick ones due
                free = d == t.later or (places > 0 if d == day else d not in taken and not self.label(d) and load.get(d, 0) <= 2)
                if free and not self.closed(t.row.get("not_on"), d):
                    t.due, t.when = d, f"↻ {day_name(d)}"
                    taken.add(d)
                    places -= d == day
                    break

    def day_after(self, t):
        """Where postponing puts a task: the next day it can be done, busy or not. None for appointments and tasks without a day."""
        day = self.today()
        if not t.due or t.clock or t.done:
            return None
        # a rolling task that only got a later day by itself counts from today
        after = day if t.kind == "rolling" and t.due != t.later and t.due > day + timedelta(days=1) else max(t.due, day)
        return next((d for d in (after + timedelta(days=n) for n in range(1, 120)) if not self.closed(t.row.get("not_on"), d)), None)

    def load(self):
        """Everything the window and the message show."""
        today, saved, file = self.today(), self.state(), self.file()
        tomorrow, order = today + timedelta(days=1), saved["order"]
        tasks = self.tasks(file)
        groups = {kind: [t for t in tasks if t.kind == kind] for kind in ("dated", "rolling", "undated")}
        for t in tasks:
            to, when = saved["later"].get(t.id, ("", ""))  # postponed; no longer counts once the date in the file is changed
            t.later = date.fromisoformat(to) if to >= f"{today}" and when == t.when and not t.done else None
            postponed = t.due and t.later and t.later > max(t.due, today)
            if postponed:
                t.due = t.later
            # show the new day, or today if rolled over; the file keeps the old date, and so do missed appointments
            if t.due and (postponed or t.due < today) and not t.done and not t.clock:
                t.when = re.sub(DATE, f"↻ {day_name(max(t.due, today))}", t.when, count=1, flags=re.I)
        moved = [t.id for t in tasks if t.id in order.get("all", [])]  # in the order of the file
        finished = [t for t in tasks if (t.done or "").startswith(f"{today}")]  # ticked in the file, by hand or by an agent
        finished += [self.task(Row(d["kind"], -1, list(d["cells"].values()), list(d["cells"])), d["id"], d["done"]) for d in saved["ticked"] if d["done"].startswith(f"{today}")]
        self.roll(groups["rolling"], groups["dated"], moved)
        for t in tasks:
            t.next_day = self.day_after(t)
        ticks = saved["days"].get(f"{today}", {})
        quick_first = len(tasks) if ticks.get("quick first") else self.config.quick_first

        def plan(day, due, quick_first):
            return by_hand(by_hand(arrange(due, day, quick_first), moved), order.get(f"{day}", []))
        is_open = [t for t in tasks if t.due and not t.done]
        habits = [{"name": plain(r.get("habit")), "count": "count" in split_tags(r.get("tags")), "value": ticks.get("habits", {}).get(plain(r.get("habit")), 0)}
                  for r in file.rows("habits") if not r.get("on") or self.on(r.get("on"), today)]
        calls = [{"who": plain(r.get("who")), "number": plain(r.get("number")), "row": r} for r in file.rows("calls")]
        calls = {day: [c | {"hours": h} for c in calls if (h := self.hours(c["row"].get("reachable"), day))] for day in (today, tomorrow)}
        return {"today": plan(today, [t for t in is_open if t.due <= today], quick_first),
                "tomorrow": plan(tomorrow, [t for t in is_open if t.due == tomorrow], self.config.quick_first),
                "finished": sorted(finished, key=lambda t: (t.done[11:] < f"{self.config.day_starts:%H:%M}", t.done)),  # after midnight comes last
                "habits": habits, "calls": [c for c in calls[today] if c["who"] not in ticks.get("called", [])], "calls_tomorrow": calls[tomorrow],
                "labels": (self.label(today), self.label(tomorrow)), "quick_first": bool(ticks.get("quick first")),
                "by_hand": f"{today}" in order, "moved": bool(moved), **groups}

    # --- State and log ---

    def state(self):
        try:
            saved = json.loads(self.config.state.read_text(encoding="utf-8"))
        except FileNotFoundError:
            saved = {}
        except ValueError:
            raise ConfigError(f"{self.config.state} is damaged. Delete it: only today's habits, your order and undoing today's ticks are lost") from None
        return {"days": {}, "order": {}, "later": {}, "window": {}, "ticked": []} | saved

    def save_state(self, saved):
        today = f"{self.today()}"
        saved["days"] = {d: v for d, v in saved["days"].items() if d >= today}  # yesterday's habits are only in the log
        saved["order"] = {d: v for d, v in saved["order"].items() if d >= today}  # "all" sorts after every date
        saved["later"] = {i: v for i, v in saved["later"].items() if v[0] >= today}
        saved["ticked"] = [t for t in saved["ticked"] if t["done"] >= today]
        write(self.config.state, json.dumps(saved, ensure_ascii=False, indent=1))

    def log(self, action, what, **more):
        if self.config.log:
            self.config.log.parent.mkdir(parents=True, exist_ok=True)
            line = {"time": f"{datetime.now():%Y-%m-%d %H:%M:%S}", "from": self.source, "action": action, "what": what} | more
            with self.config.log.open("a", encoding="utf-8") as file:
                file.write(json.dumps(line, ensure_ascii=False) + "\n")

    # --- Changes. Each reads the list again first, so an edit made elsewhere in the meantime isn't lost ---

    def open(self, key):
        """The list and one task in it, by id or exact title."""
        file = self.file()
        for t in self.tasks(file):
            if key in (t.id, t.title):
                return file, t
        raise ConfigError(f"No task {key!r} in {self.config.list}")

    def set_tags(self, key, add=(), drop=()):
        file, t = self.open(key)
        tags = [tag for tag in t.tags if tag not in drop and not ("done" in drop and tag.startswith("done"))]
        file.update(t.row, {"tags": ", ".join(tags + [a for a in add if a not in tags])})
        file.save()
        return t

    def tick(self, key):
        """Tick a task: its row moves to the archive. Until the day is over, undo puts it back. A monthly one stays, with the next month."""
        file, t = self.open(key)
        done = t.done or f"{self.today()} {datetime.now():%H:%M}"
        cells = {c: t.row.get(c) for c in t.row.columns}
        if t.done:
            cells["tags"] = ", ".join(tag for tag in t.tags if not tag.startswith("done"))
        entry = {"id": t.id, "title": t.title, "done": done, "kind": t.kind, "place": file.place(t.row), "cells": cells,
                 "archived": self.to_archive([(done, t)])[0]}  # first, so nothing is lost if the next step fails
        entry["next"] = self.close(file, t)
        file.save()
        saved = self.state()
        saved["ticked"].append(entry)
        self.save_state(saved)
        self.log("done", t.title, kind="task")
        return t

    def close(self, file, t):
        """Take a finished task out of the list, or move one with "each month" to the next month. Returns its new date, if any."""
        if "each month" not in t.when.lower() or not t.due:
            file.remove(t.row)
            return None
        when = next_month(t.when, t.due)
        file.update(t.row, {"when": when, "tags": ", ".join(tag for tag in t.tags if not tag.startswith("done"))})
        return when

    def undo(self, key):
        """Take back a tick of today, by id or exact title: the row goes back to its old place."""
        saved = self.state()
        d = next((d for d in reversed(saved["ticked"]) if key in (d["id"], d["title"])), None)
        if not d:
            t = self.open(key)[1]
            if t.done:  # ticked in the file, by hand or by an agent
                self.set_tags(t.id, drop=["done"])
                self.log("undo", t.title, kind="task")
            return t
        path = self.config.archive
        lines = path.read_bytes().decode("utf-8").splitlines(keepends=True) if path.exists() else []
        place = next((n for n, line in enumerate(lines) if line.strip() == d["archived"]), None)
        if place is None:
            raise ConfigError(f'"{d["title"]}" was changed in {path} or is gone, so move it back there by hand')
        file = self.file()
        rows = file.rows(d["kind"])
        monthly = next((t.row for t in self.tasks(file) if d.get("next") and t.title == d["title"] and t.when == d["next"]), None)
        if monthly:
            file.update(monthly, d["cells"])
        else:
            file.insert(d["kind"], d["cells"], rows[d["place"]] if d["place"] < len(rows) else None)
        file.save()  # first, so nothing is lost if the next step fails
        write(path, "".join(lines[:place] + lines[place + 1:]))
        saved["ticked"].remove(d)
        self.save_state(saved)
        self.log("undo", d["title"], kind="task")
        return self.task(Row(d["kind"], -1, list(d["cells"].values()), list(d["cells"])), d["id"])

    def set_priority(self, key, priority):
        t = self.set_tags(key, [] if priority == "normal" else [priority], PRIORITIES)
        self.log("priority", t.title, kind="task", value=priority)

    def set_quick(self, key, quick):
        self.set_tags(key, ["quick"] if quick else [], ["quick"])

    def postpone(self, key, back=False):
        """Move a task, by id or exact title, to the next day it can be done, or take that back. The file keeps its date."""
        data = self.load()
        t = next((t for kind in ("dated", "rolling") for t in data[kind] if key in (t.id, t.title)), None)
        if not t or not back and not t.next_day:
            raise ConfigError("This task can't be postponed. Change its date with Edit")
        saved = self.state()
        saved["later"].pop(t.id, None)
        if not back:
            saved["later"][t.id] = [f"{t.next_day}", t.row.get("when") if t.kind == "dated" else ""]
        self.save_state(saved)
        self.log("postpone undone" if back else "postpone", t.title, kind="task", **({} if back else {"to": f"{t.next_day}"}))
        return t.title if back else f"{t.title}: {t.next_day:%a}, {day_name(t.next_day)}"

    def edit(self, key, kind, title, next_action, when=""):
        """Change a task, or add one if key is None. A new kind moves it to that table."""
        title = " ".join(title.split())
        if not title:
            raise ConfigError("The task needs a name")
        file, t = self.open(key) if key else (self.file(), None)
        unchanged = t and t.when and t.when == when.strip()  # may also be just "January"
        if kind == "dated" and not unchanged and not parse_when(when, self.today()):
            raise ConfigError('The date looks like "Jan 31", "2027-01-31" or "Jan 31, 10:15"')
        values = {"task": title, "next": " ".join(next_action.split())} | ({"when": when.strip()} if kind == "dated" else {})
        if t and t.kind == kind:
            file.update(t.row, values)
        else:
            if t:
                kept = {c: t.row.get(c) for c in t.row.columns if c not in ("when", "not_on")}  # also columns only the user knows
                values = kept | values
                file.remove(t.row)
            before = None
            if kind == "dated":  # keep the table sorted by date
                day = parse_when(when, self.today())
                before = next((o.row for o in self.tasks(file) if o.kind == "dated" and o.due and o.due > day), None)
            file.insert(kind, values, before)
        file.save()
        if t:
            saved, new = self.state(), task_id(plain(title))
            saved["order"] = {d: [new if i == t.id else i for i in ids] for d, ids in saved["order"].items()}
            saved["later"] = {new if i == t.id else i: v for i, v in saved["later"].items()}
            self.save_state(saved)
        else:
            self.log("add", title, kind="task")

    def delete(self, key):
        file, t = self.open(key)
        self.log("delete", t.title, kind="task", row=file.lines[t.row.line].strip())  # the whole row, so it can be put back
        file.remove(t.row)
        file.save()

    def move(self, group, key, target):
        """Put a task where another one is now, both by id. In "today" or "tomorrow" that counts for the day; in a table it moves the row for good."""
        ids = [t.id for t in self.load()[group]]
        if key not in ids or target not in ids:
            raise ConfigError("The list has changed in the meantime. Try again")
        old, position = ids.index(key), ids.index(target)
        saved = self.state()
        if group in ("today", "tomorrow"):
            ids.insert(position, ids.pop(old))
            saved["order"][f"{self.today() + timedelta(days=group == 'tomorrow')}"] = ids
        else:
            file, t = self.open(key)
            file.move(t.row, next(o for o in self.tasks(file) if o.id == target).row)
            file.save()
            passed = ids[min(old, position):max(old, position) + 1]  # only these are now in an order chosen by hand
            known = set(ids) | {t.id for t in self.tasks(file)}
            saved["order"]["all"] = [i for i in dict.fromkeys(saved["order"].get("all", []) + passed) if i in known]
        self.save_state(saved)

    def automatic(self, day=None):
        """Forget the order set by hand, for today or (day="all") in the whole list."""
        saved = self.state()
        saved["order"].pop(day or f"{self.today()}", None)
        self.save_state(saved)

    def mark(self, change):
        """Change today's part of the state."""
        saved = self.state()
        change(saved["days"].setdefault(f"{self.today()}", {}))
        self.save_state(saved)

    def quick_first(self):
        """Switch: all quick tasks before the bigger ones, for today only."""
        self.mark(lambda day: day.update({"quick first": not day.get("quick first")}))

    def habit(self, name, step=1):
        """Tick a habit or take it back; one with the tag "count" goes up or down by step."""
        habit = next((h for h in self.load()["habits"] if h["name"] == name), None)
        if not habit:
            raise ConfigError(f"No habit {name!r} today")
        old = habit["value"]
        new = max(0, old + step) if habit["count"] else int(not old)
        if new != old:
            self.mark(lambda day: day.setdefault("habits", {}).update({name: new}))
            self.log("done" if new > old else "undo", name, kind="habit", **({"count": new} if habit["count"] else {}))

    def called(self, who):
        """Tried today; the next call moves up, and this one is back tomorrow."""
        self.mark(lambda day: day.setdefault("called", []).append(who))
        self.log("done", who, kind="call")

    def to_archive(self, ticked):
        """Add [(when it was ticked, task)] at the top of the archive. Returns the new lines."""
        path = self.config.archive
        text = path.read_bytes().decode("utf-8") if path.exists() else "# Archive\n\n| Done | Task | Next action |\n|---|---|---|\n"
        top = re.search(r"^\|[-:| ]+\|[ \t]*(\r?\n|\Z)", text, re.M)
        if not top:
            raise ConfigError(f"{path} has no table to add to")
        eol = "\r\n" if "\r\n" in text else "\n"
        new = [join([done, t.row.get("task"), t.next]) for done, t in ticked]
        write(path, text[:top.end()] + eol * (not top[1]) + "".join(line + eol for line in new) + text[top.end():])
        return new

    def archive(self):
        """Move rows that got "done" in the file, by hand or by an agent, to the archive. Returns their titles."""
        file = self.file()
        done = sorted((t for t in self.tasks(file) if t.done), key=lambda t: t.done, reverse=True)
        if done:
            self.to_archive([(t.done, t) for t in done])  # first, so nothing is lost if the next step fails
            for t in sorted(done, key=lambda t: t.row.line, reverse=True):
                self.close(file, t)
            file.save()
        return [t.title for t in done]

    # --- Check ---

    def check(self):
        """Everything in the list that would be ignored or misread, as "line: problem"."""
        file, problems, titles = self.file(), [], set()
        names = self.config.headings
        for kind in names:
            if file.header(kind) is None:
                if kind in ("dated", "undated"):
                    problems.append((0, f'no table under a heading "{names[kind]}"'))
                continue
            for column in {"dated": ("when", "task", "next"), "rolling": ("task", "next"), "undated": ("task", "next"),
                           "habits": ("habit",), "calls": ("who", "reachable")}[kind]:
                if column not in file.columns(kind):
                    problems.append((file.header(kind) + 1, f'the table "{names[kind]}" has no column "{self.config.columns[column]}"'))
            for row in file.rows(kind):
                if len(row.cells) > len(row.columns):
                    problems.append((row.line + 1, "more cells than columns; write a | inside a cell as \\|"))
                for column in ("on", "not_on", "reachable"):
                    if (text := row.get(column)) and not weekdays(text) and "holiday" not in text.lower() and not (column == "not_on" and re.search(rf"\b(before|after) {CLOCK}", text, re.I)):
                        problems.append((row.line + 1, f'no weekday in "{text}"'))
                if kind == "calls" and not re.search(HOURS, row.get("reachable")):
                    problems.append((row.line + 1, "no opening hours like 09:00–12:00"))
                for tag in split_tags(row.get("tags")):
                    known = "count" if kind == "habits" else r"quick|high|low|done \d{4}-\d\d-\d\d( \d\d:\d\d)?"
                    if not re.fullmatch(known, tag):
                        problems.append((row.line + 1, f'the tag "{tag}" has no meaning here'))
        for t in self.tasks(file):
            line = t.row.line + 1
            if t.kind == "dated" and not t.due:
                problems.append((line, f'no exact day in "{t.when}"; it only shows under All'))
            if not t.title or not t.next:
                problems.append((line, "no task" if not t.title else f'"{t.title}" has no next action'))
            if t.title in titles:
                problems.append((line, f'"{t.title}" is there twice'))
            titles.add(t.title)
        return [f"line {n}: {text}" if n else text for n, text in sorted(problems)]

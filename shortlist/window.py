"""The window. It only shows what the tracker says and passes clicks on to it."""
import hashlib
import socket
import sys
import threading
import tkinter as tk
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import messagebox

from .config import ConfigError
from .tracker import MARKS, MONTHS, PRIORITIES, Tracker, day_name

WINDOWS = sys.platform == "win32"
FONT = "Segoe UI" if WINDOWS else "Helvetica"
WIDTH = 330
KINDS = (("dated", "On a day"), ("rolling", "When there's time"), ("undated", "No date"))


def theme(setting):
    """"light" or "dark". "system" follows the app mode of Windows; elsewhere it's dark."""
    if setting != "system" or not WINDOWS:
        return "dark" if setting == "system" else setting
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return "light" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "dark"
    except OSError:
        return "dark"


class Window:
    def __init__(self, tracker, server=None):
        self.tracker, self.server = tracker, server
        self.root = root = tk.Tk()
        root.title("Shortlist")
        root.overrideredirect(True)
        if WINDOWS:
            root.iconbitmap(default=str(Path(__file__).with_name("shortlist.ico")))
        self.scale = root.winfo_fpixels("1i") / 96
        self.width = self.px(WIDTH)
        place = tracker.state()["window"]
        self.tab, self.small, self.pinned = "today", place.get("small", False), place.get("pinned", False)
        self.tomorrow = self.more = self.names = False
        self.shift = self.scroll = 0
        self.seen, self.drag, self.form, self.error = None, None, None, ""
        self.shown = {}  # group: [(task, its frame)], to find where a task is dropped
        self.knocks = []
        self.body = tk.Frame(root)
        self.body.pack(fill="both", expand=True)
        self.draw()
        self.place(place)
        if server:
            threading.Thread(target=self.listen, daemon=True).start()
        self.watch()

    def px(self, n):
        return round(n * self.scale)

    # --- Place on the screen ---

    def place(self, saved):
        root = self.root
        x, y = saved.get("x"), saved.get("y")
        left, top, wide, high = 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()
        if WINDOWS:  # all screens together
            from ctypes import byref, c_int, windll
            left, top, wide, high = (windll.user32.GetSystemMetrics(n) for n in (76, 77, 78, 79))
        if x is None or not (left <= x <= left + wide - self.px(60) and top <= y <= top + high - self.px(60)):  # new, or that screen is unplugged
            x, y = root.winfo_screenwidth() - self.width - self.px(16), self.px(16)
        root.geometry(f"+{x}+{y}")
        root.attributes("-topmost", self.pinned)
        if WINDOWS:  # rounded corners (Windows 11)
            windll.dwmapi.DwmSetWindowAttribute(windll.user32.GetParent(root.winfo_id()) or root.winfo_id(), 33, byref(c_int(2)), 4)
        self.to_front()
        root.update()
        root.geometry(f"+{x}+{y}")  # again, because the first one is lost while the window is being created

    def remember(self, **changes):
        saved = self.tracker.state()
        saved["window"].update(changes)
        self.tracker.save_state(saved)

    def to_front(self):
        self.root.attributes("-topmost", True)
        self.root.attributes("-topmost", self.pinned)
        self.root.lift()
        self.root.focus_force()

    def listen(self):  # another start knocks here instead of opening a second window
        while True:
            self.server.accept()[0].close()
            self.knocks.append(1)

    def signature(self):
        config = self.tracker.config
        return [p.stat().st_mtime if p.exists() else 0 for p in (config.list, config.state)] + [self.tracker.today(), datetime.now().hour, datetime.now().minute // 30, theme(config.theme)]  # each half hour, for tasks with hours

    def watch(self):
        if self.knocks:
            self.knocks.clear()
            if self.small:
                self.shrink()
            self.to_front()
        if self.seen != self.signature() and not self.drag:
            self.draw()
        self.root.after(400, self.watch)

    # --- Building blocks ---

    def do(self, action, *arguments, **more):
        """Run a change, then show the result, or what went wrong."""
        self.error = ""
        try:
            action(*arguments, **more)
        except (ConfigError, OSError) as error:
            self.error = str(error)
        self.draw()

    def label(self, parent, text, color="text", size=10, bold=False, strike=False, action=None, right=None, indent=0, pad=(0, 0), wrap=0):
        style = " ".join(s for s, on in (("bold", bold), ("overstrike", strike)) if on) or "normal"
        widget = tk.Label(parent, text=text, fg=self.colors[color], bg=parent["bg"], font=(FONT, size, style),
                          justify="left", anchor="w", wraplength=self.width - self.px(46 + indent + wrap))
        widget.pack(fill="x", padx=(self.px(indent), 0), pady=(self.px(pad[0]), self.px(pad[1])))
        if action:
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", lambda e: self.do(action))
        if right:
            widget.bind("<Button-3>", lambda e: self.do(right))
        return widget

    def circle(self, parent, on):
        """A line with a circle in its own column, so longer texts wrap beside it."""
        line = tk.Frame(parent, bg=parent["bg"])
        line.pack(fill="x")
        mark = tk.Label(line, text="●" if on else "○", fg=self.colors["accent" if on else "text"], bg=parent["bg"], font=(FONT, 10), width=2, anchor="w")
        mark.pack(side="left", anchor="n")
        return line, mark

    def tickable(self, parent, text, on, action, right=None):
        line, mark = self.circle(parent, on)
        widget = self.label(line, text, "dim" if on else "text", action=action, right=right, wrap=24)
        mark.bind("<Button-1>", lambda e: self.do(action))
        if right:
            mark.bind("<Button-3>", lambda e: self.do(right))
        return widget

    def card(self, parent, title, color="accent"):
        frame = tk.Frame(parent, bg=self.colors["card"], padx=self.px(12), pady=self.px(9))
        frame.pack(fill="x", padx=self.px(10), pady=(0, self.px(8)))
        self.label(frame, title, color, 9, True, pad=(0, 3))
        return frame

    def pill(self, frame, text):
        if text:
            pill = tk.Frame(frame, bg=self.colors["second"])
            pill.pack(anchor="w", pady=(self.px(1), self.px(5)))
            tk.Label(pill, text=text, fg=self.colors["background"], bg=pill["bg"], font=(FONT, 9, "bold"), padx=self.px(7), pady=self.px(1)).pack()

    def entry(self, parent, t, group=None, show_when=False):
        """One task. A group makes it possible to drag it."""
        frame = tk.Frame(parent, bg=parent["bg"])
        frame.pack(fill="x", pady=(self.px(3), 0))
        line, mark = self.circle(frame, bool(t.done))
        at = f"{t.done[11:]} · " if t.done and t.done[11:] else ""
        when = "" if t.done else t.when if show_when else t.clock
        when = f"{when} · " if when else ""
        title = self.label(line, f"{'' if t.done else MARKS[t.priority] if show_when else t.marks}{at}{when}{t.title}", "dim" if t.done or t.priority == "low" else "text",
                           bold=not t.done, strike=bool(t.done), wrap=24)
        title.configure(cursor="hand2")
        widgets = [mark, title]
        if not t.done and t.step:
            widgets.append(self.label(frame, t.step, "dim", 9, indent=22, pad=(0, 3)))
        if group:
            self.shown.setdefault(group, []).append((t, frame))
        for widget in widgets:
            if not t.done:
                widget.bind("<Button-3>", lambda e: self.menu(e, t))
            widget.bind("<ButtonPress-1>", lambda e: self.press(e, t, group))
            widget.bind("<B1-Motion>", self.motion)
            widget.bind("<ButtonRelease-1>", lambda e, tick=widget in (mark, title): self.release(t, tick))

    # --- Dragging a task: a click without movement ticks it ---

    def press(self, event, t, group):
        self.drag = {"task": t, "group": group, "y": event.y_root, "to": None, "line": None}

    def motion(self, event):
        d = self.drag
        if not d or not d["group"] or not d["line"] and abs(event.y_root - d["y"]) < self.px(6):
            return
        tasks = self.shown[d["group"]]
        old = next(n for n, (t, _) in enumerate(tasks) if t is d["task"])
        gap = sum(event.y_root > f.winfo_rooty() + f.winfo_height() / 2 for _, f in tasks)  # how many tasks are above the pointer
        d["to"] = gap - (gap > old)
        if not d["line"]:
            d["line"] = tk.Frame(tasks[0][1].master, bg=self.colors["accent"], height=self.px(2))
        frame = tasks[min(gap, len(tasks) - 1)][1]
        d["line"].place(x=0, relwidth=1, y=frame.winfo_y() + (frame.winfo_height() if gap == len(tasks) else -self.px(2)))
        d["line"].lift()

    def release(self, t, tick):
        d, self.drag = self.drag, None
        if not d:
            return
        if d["line"]:
            target = self.shown[d["group"]][d["to"]][0]
            if target is t:
                self.draw()
            else:
                self.do(self.tracker.move, d["group"], t.id, target.id)
        elif tick:
            self.do(self.tracker.undo if t.done else self.tracker.tick, t.id)

    # --- Changing a task ---

    def menu(self, event, t):
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Edit…", command=lambda: self.edit(t))
        if t.next_day:
            menu.add_command(label=f"Move to {t.next_day:%a}, {day_name(t.next_day)}", command=lambda: self.do(self.tracker.postpone, t.id))
        if t.later and t.later > self.tracker.today():
            menu.add_command(label="Undo the move", command=lambda: self.do(self.tracker.postpone, t.id, True))
        menu.add_separator()
        self.priority, self.quick = tk.StringVar(value=t.priority), tk.BooleanVar(value=t.quick)  # kept, or the marks vanish
        for name in PRIORITIES:
            menu.add_radiobutton(label=f"{MARKS[name]}{name.capitalize()} priority", variable=self.priority, value=name,
                                 command=lambda n=name: self.do(self.tracker.set_priority, t.id, n))
        menu.add_separator()
        menu.add_checkbutton(label="Quick", variable=self.quick, command=lambda: self.do(self.tracker.set_quick, t.id, not t.quick))
        menu.tk_popup(event.x_root, event.y_root)

    def edit(self, t=None):
        """The form for a task, or for a new one."""
        if self.form:
            self.form.destroy()
        colors, px, day = self.colors, self.px, self.tracker.today()
        self.form = form = tk.Toplevel(self.root, bg=colors["card"], padx=px(14), pady=px(12))
        form.title("Edit task" if t else "New task")
        form.resizable(False, False)
        form.attributes("-topmost", True)
        look = {"bg": colors["background"], "fg": colors["text"], "insertbackground": colors["text"], "font": (FONT, 10), "relief": "flat", "highlightthickness": 1,
                "highlightbackground": colors["dim"], "highlightcolor": colors["accent"]}
        title, when, following = tk.Entry(form, width=46, **look), tk.Entry(form, width=22, **look), tk.Text(form, width=46, height=4, wrap="word", **look)
        kind = tk.StringVar(form, t.kind if t else "dated")
        title.insert(0, t.row.get("task") if t else "")
        following.insert("1.0", t.next if t else "")
        when.insert(0, t.row.get("when") if t and t.kind == "dated" else f"{MONTHS[day.month - 1]} {day.day}")

        def text(words, color="dim"):
            return tk.Label(form, text=words, fg=colors[color], bg=colors["card"], font=(FONT, 9), anchor="w", justify="left", wraplength=px(330))
        text("Task").pack(fill="x")
        title.pack(fill="x", pady=(0, px(8)))
        text("Next action, starting with one step you can do now").pack(fill="x")
        following.pack(fill="x", pady=(0, px(8)))
        choice = tk.Frame(form, bg=colors["card"])
        choice.pack(fill="x")
        for value, name in KINDS:
            tk.Radiobutton(choice, text=name, variable=kind, value=value, bg=colors["card"], fg=colors["text"], selectcolor=colors["background"], font=(FONT, 9),
                           activebackground=colors["card"], activeforeground=colors["text"],
                           command=lambda: when.configure(state="normal" if kind.get() == "dated" else "disabled", disabledbackground=colors["card"])).pack(side="left")
        when.pack(anchor="w", pady=(px(4), px(4)))
        if kind.get() != "dated":
            when.configure(state="disabled", disabledbackground=colors["card"])
        problem = text("", "accent")
        problem.pack(fill="x")

        def close():
            self.form = None
            form.destroy()

        def attempt(action, *arguments):
            try:
                action(*arguments)
            except (ConfigError, OSError) as error:
                problem.configure(text=str(error))
            else:
                close()
                self.draw()

        def save(event=None):
            attempt(self.tracker.edit, t.id if t else None, kind.get(), title.get(), following.get("1.0", "end"), when.get())
            return "break"

        def delete():
            if messagebox.askyesno("Delete task", f"Delete “{t.title}”? It won't be in the archive.", parent=form):
                attempt(self.tracker.delete, t.id)
        buttons = tk.Frame(form, bg=colors["card"])
        buttons.pack(fill="x", pady=(px(6), 0))
        for name, action, color, side in (("Save", save, "accent", "right"), ("Cancel", close, "dim", "right")) + ((("Delete", delete, "dim", "left"),) if t else ()):
            tk.Button(buttons, text=name, command=action, fg=colors["background"] if name == "Save" else colors["text"], bg=colors["accent"] if name == "Save" else colors["background"],
                      relief="flat", font=(FONT, 9, "bold"), padx=px(10)).pack(side=side, padx=(px(6), 0) if side == "right" else 0)
        form.bind("<Escape>", lambda e: close())
        title.bind("<Return>", save)
        form.bind("<Control-Return>", save)
        form.protocol("WM_DELETE_WINDOW", close)
        form.update_idletasks()
        x, screen = self.root.winfo_x(), self.root.winfo_screenwidth()
        if x % screen > screen / 2:  # near the right edge: line up the right sides, so it stays on the screen
            x += self.root.winfo_width() - form.winfo_reqwidth() - px(16)
        form.geometry(f"+{x}+{self.root.winfo_y() + px(40)}")
        title.focus_force()

    # --- The tabs ---

    def draw_today(self, data, parent):
        label, tracker = self.label, self.tracker
        frame = self.card(parent, "Today")
        self.pill(frame, data["labels"][0])
        due = data["today"]
        limit = tracker.config.show
        for t in due[:limit + 7 if self.more else limit]:
            self.entry(frame, t, "today")
        if not due:
            label(frame, "Nothing is due.", "dim")
        if len(due) > limit:
            label(frame, "Show less" if self.more else "More due  ›", "dim", 9, action=self.toggle("more"), pad=(4, 0))
        if data["by_hand"]:
            label(frame, "Back to the automatic order", "dim", 8, action=tracker.automatic, pad=(4, 0))
        elif any(t.quick for t in due) and not all(t.quick for t in due):
            label(frame, "All quick ones first: on" if data["quick_first"] else "All quick ones first", "dim", 8, action=tracker.quick_first, pad=(4, 0))
        for t in data["finished"]:
            if t.due != tracker.today() + timedelta(days=1):
                self.entry(frame, t)
        if data["habits"]:
            frame = self.card(parent, "Habits")
            for h in data["habits"]:  # a count goes up with a click and down with a right-click; no "0", which would read as a verdict
                self.tickable(frame, f"{h['name']}: {h['value']}" if h["count"] and h["value"] else h["name"], bool(h["value"]),
                              lambda n=h["name"]: tracker.habit(n), (lambda n=h["name"]: tracker.habit(n, -1)) if h["count"] else None)
        if data["calls"]:
            frame = self.card(parent, "Next call: tick it once you've tried today")
            call = data["calls"][0]
            self.tickable(frame, call["number"] or "Call", False, lambda: tracker.called(call["who"]))
            label(frame, f"Today {call['hours']}", "dim", 9, indent=22)
            self.caller(frame, call)
        label(parent, "Hide tomorrow" if self.tomorrow else "Show tomorrow  ›", "dim", 9, action=self.show_tomorrow, indent=22, pad=(0, 8))

    def draw_tomorrow(self, data, parent):
        frame = self.card(parent, "Tomorrow", "second")
        self.pill(frame, data["labels"][1])
        for t in data["tomorrow"]:
            self.entry(frame, t, "tomorrow")
        if not data["tomorrow"]:
            self.label(frame, "Nothing planned.", "dim")
        for t in data["finished"]:
            if t.due == self.tracker.today() + timedelta(days=1):
                self.entry(frame, t)
        if data["calls_tomorrow"]:
            frame = self.card(parent, "Calls tomorrow", "second")
            for call in data["calls_tomorrow"]:
                self.label(frame, call["number"] or "Call", pad=(2, 0))
                self.label(frame, call["hours"], "dim", 9, indent=22)
                self.caller(frame, call)

    def caller(self, frame, call):
        """The name is hidden until clicked, since others may see the screen."""
        hidden = self.tracker.config.hide_callers and not self.names
        self.label(frame, "Who?" if hidden else call["who"], "dim", 8 if hidden else 9, indent=22, action=self.toggle("names"))

    def toggle(self, name):
        return lambda: setattr(self, name, not getattr(self, name))

    def show_tomorrow(self):
        self.tomorrow = not self.tomorrow
        x, screen = self.root.winfo_x(), self.root.winfo_screenwidth()
        if self.tomorrow:  # move left if the second column would cross the edge of the screen
            self.shift = max(0, x % screen + 2 * self.width - screen)
        self.root.geometry(f"+{x - self.shift if self.tomorrow else x + self.shift}+{self.root.winfo_y()}")

    def draw_all(self, data):
        width, card = self.width - self.px(20), self.colors["card"]
        outer = tk.Frame(self.body, bg=card)
        outer.pack(fill="x", padx=self.px(10), pady=(0, self.px(8)))
        canvas = tk.Canvas(outer, bg=card, highlightthickness=0, width=width, yscrollincrement=self.px(12))
        inner = tk.Frame(canvas, bg=card, padx=self.px(12), pady=self.px(9))
        canvas.create_window(0, 0, window=inner, anchor="nw", width=width)
        canvas.pack()
        for kind, name in KINDS:
            if data[kind]:
                section = tk.Frame(inner, bg=card)
                section.pack(fill="x")
                self.label(section, name, "accent", 9, True, pad=(6, 3))
                for t in data[kind]:
                    self.entry(section, t, kind, True)
        if not any(data[kind] for kind, _ in KINDS):
            self.label(inner, "The list is empty.", "dim")
        for text, action, on in (("Move tasks marked done to the archive", self.tracker.archive, any(t.done for kind, _ in KINDS for t in data[kind])),
                                 ("Back to the automatic order", lambda: self.tracker.automatic("all"), data["moved"])):
            if on:
                self.label(inner, text, "dim", 9, action=action, pad=(8, 0))
        inner.update_idletasks()
        canvas.configure(scrollregion=(0, 0, 0, inner.winfo_reqheight()), height=min(self.px(560), inner.winfo_reqheight()))
        canvas.yview_moveto(self.scroll)

        def wheel(event):
            if inner.winfo_reqheight() > canvas.winfo_height():
                canvas.yview_scroll(-event.delta // 40 if WINDOWS else -event.delta, "units")
                self.scroll = canvas.yview()[0]

        def bind(widget):
            widget.bind("<MouseWheel>", wheel)
            for child in widget.winfo_children():
                bind(child)
        bind(canvas)

    def draw(self):
        for child in self.body.winfo_children():
            child.destroy()
        self.shown, px, problem = {}, self.px, self.error
        self.colors = self.tracker.config.colors[theme(self.tracker.config.theme)]
        for widget in (self.root, self.body):
            widget.configure(bg=self.colors["background"])
        try:
            data = self.tracker.load()
        except (ConfigError, OSError) as error:  # say so instead of closing
            data, problem = None, str(error)
        top = tk.Frame(self.body, bg=self.colors["background"])
        top.pack(fill="x", padx=px(14), pady=(px(8), px(6)))
        for text, action in (("×", self.root.destroy), ("▾" if self.small else "▴", self.shrink), ("📌", self.pin), ("+", self.edit)):
            button = tk.Label(top, text=text, fg=self.colors["accent" if text == "📌" and self.pinned else "dim"], bg=top["bg"], font=(FONT, 11), cursor="hand2", padx=px(4))
            button.pack(side="right")
            button.bind("<Button-1>", lambda e, a=action: a())
        grips = [top]
        if self.small:
            first = data["today"][0].title if data and data["today"] else "Nothing is due."
            title = tk.Label(top, text=first, fg=self.colors["text"], bg=top["bg"], font=(FONT, 10, "bold"), anchor="w", justify="left", wraplength=self.width - px(120))
            title.pack(side="left")
            grips.append(title)
        else:
            for name in ("today", "all"):
                tab = tk.Label(top, text=name.capitalize(), fg=self.colors["accent" if self.tab == name else "dim"], bg=top["bg"], font=(FONT, 10, "bold"), cursor="hand2", padx=px(5))
                tab.pack(side="left")
                tab.bind("<Button-1>", lambda e, n=name: (setattr(self, "tab", n), self.draw()))
        if problem:
            self.label(self.body, problem, "accent", 9, indent=14, pad=(2, 8))
        wide = self.tomorrow and self.tab == "today" and not self.small
        if data and not self.small:
            if self.tab == "all":
                self.draw_all(data)
            else:
                columns = tk.Frame(self.body, bg=self.colors["background"])
                columns.pack(anchor="w")
                for n, part in enumerate([self.draw_today] + [self.draw_tomorrow] * self.tomorrow):
                    column = tk.Frame(columns, bg=self.colors["background"])
                    columns.columnconfigure(n, minsize=self.width)
                    column.grid(row=0, column=n, sticky="new")
                    part(data, column)
        for grip in grips:
            grip.configure(cursor="fleur")
            grip.bind("<ButtonPress-1>", lambda e: setattr(self, "grab", (e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y())))
            grip.bind("<B1-Motion>", lambda e: self.root.geometry(f"+{e.x_root - self.grab[0]}+{e.y_root - self.grab[1]}"))
            grip.bind("<ButtonRelease-1>", lambda e: self.remember(x=self.root.winfo_x(), y=self.root.winfo_y()))
        self.root.update_idletasks()
        self.root.geometry(f"{self.width * (2 if wide else 1)}x{self.body.winfo_reqheight()}")
        self.seen = self.signature()

    def shrink(self):
        self.small = not self.small
        self.remember(small=self.small)
        self.draw()

    def pin(self):
        self.pinned = not self.pinned
        self.root.attributes("-topmost", self.pinned)
        self.remember(pinned=self.pinned)
        self.draw()


def run(path=None):
    """Open the window, or bring the open one for these settings to the front."""
    tracker = Tracker(path, "window")
    port = 47700 + int(hashlib.md5(str(tracker.config.path).encode()).hexdigest(), 16) % 1000  # one per settings file
    server = socket.socket()
    try:
        server.bind(("127.0.0.1", port))
        server.listen()
    except OSError:
        socket.create_connection(("127.0.0.1", port), 2).close()
        return
    if WINDOWS:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(2)
    Window(tracker, server).root.mainloop()

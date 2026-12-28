"""Reads and changes the tables in the markdown list. Lines that aren't changed stay exactly as they are."""
import io
import os
import re
from dataclasses import dataclass

from .config import ConfigError

COLUMNS = {"dated": ("when", "task", "next", "tags"), "rolling": ("task", "next", "not_on", "tags"),
           "undated": ("task", "next", "tags"), "habits": ("habit", "on", "tags"), "calls": ("who", "number", "reachable")}


@dataclass(eq=False)
class Row:
    kind: str
    line: int
    cells: list  # in the order of the header
    columns: list

    def get(self, column):
        return self.cells[self.columns.index(column)] if column in self.columns[:len(self.cells)] else ""


def split(line):
    r"""The cells of a table row. A | inside a cell is written \|."""
    parts = re.split(r"(?<!\\)\|", line.strip())
    parts = parts[not parts[0].strip():]
    parts = parts[:-1] if parts and not parts[-1].strip() else parts
    return [p.strip().replace("\\|", "|") for p in parts]


def join(cells):
    cells = (re.sub(r"\s*\n\s*", " ", c).strip().replace("|", "\\|") for c in cells)
    return "".join(f"| {c} " if c else "| " for c in cells) + "|"


class ListFile:
    def __init__(self, path, headings, columns):
        self.path, self.headings, self.names = path, headings, columns
        try:
            self.lines = list(io.StringIO(path.read_bytes().decode("utf-8"), newline=""))
        except FileNotFoundError:
            raise ConfigError(f"There is no list at {path}") from None
        except UnicodeDecodeError:
            raise ConfigError(f"{path} isn't saved as UTF-8") from None
        self.eol = "\r\n" if any(l.endswith("\r\n") for l in self.lines) else "\n"
        if self.lines and not self.lines[-1].endswith("\n"):
            self.lines[-1] += self.eol

    def header(self, kind):
        """The line with the column names of a table, or None."""
        inside = False
        for n, line in enumerate(self.lines):
            if re.match(r"\ufeff?#+\s", line):
                inside = line.lstrip("\ufeff#").strip().lower() == self.headings[kind].lower()
            elif inside and line.lstrip().startswith("|"):
                return n
        return None

    def columns(self, kind):
        roles = {name.lower(): role for role, name in self.names.items()}
        return [roles.get(name.lower(), name) for name in split(self.lines[self.header(kind)])]

    def rows(self, kind):
        start, found = self.header(kind), []
        if start is not None:
            columns = self.columns(kind)
            for n in range(start + 2, len(self.lines)):
                if not self.lines[n].lstrip().startswith("|"):
                    break
                if any(cells := split(self.lines[n])):
                    found.append(Row(kind, n, cells, columns))
        return found

    def write(self, n, cells):
        end = self.lines[n][len(self.lines[n].rstrip("\r\n")):]
        self.lines[n] = join(cells) + end

    def update(self, row, changes):
        """Change cells of one row. A column that the table doesn't have yet is added to it."""
        for column in [c for c, text in changes.items() if text and c not in row.columns]:
            start = self.header(row.kind)
            for n, cell in ((start, self.names.get(column, column)), (start + 1, "---"), *((r.line, "") for r in self.rows(row.kind))):
                cells = split(self.lines[n])
                self.write(n, cells + [""] * (len(row.columns) - len(cells)) + [cell])
            row.columns.append(column)
        row.cells += [""] * (len(row.columns) - len(row.cells))
        for column, text in changes.items():
            if column in row.columns:
                row.cells[row.columns.index(column)] = text
        self.write(row.line, row.cells)

    def insert(self, kind, values, before=None):
        """Add a row, at the end of its table or before another row. Creates the table if it's missing."""
        if self.header(kind) is None:
            names = [self.names[c] for c in COLUMNS[kind]]
            self.lines += [text + self.eol for text in ("", f"## {self.headings[kind]}", "", join(names), "|" + "---|" * len(names))]
        rows = self.rows(kind)
        n = before.line if before else rows[-1].line + 1 if rows else self.header(kind) + 2
        columns = self.columns(kind)
        self.lines.insert(n, self.eol)
        row = Row(kind, n, [""] * len(columns), columns)
        self.update(row, values)

    def place(self, row):
        """Which row of its table it is, counted from 0."""
        return next(n for n, r in enumerate(self.rows(row.kind)) if r.line == row.line)

    def remove(self, row):
        del self.lines[row.line]

    def move(self, row, target):
        """Put a row where another row of the same table is now."""
        self.lines.insert(target.line, self.lines.pop(row.line))

    def save(self):
        write(self.path, "".join(self.lines))


def write(path, text):
    """Write beside the file first, so a crash can't leave half of it."""
    path = path.resolve()  # keep a symlink a symlink
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(text.encode("utf-8"))
    os.replace(temporary, path)

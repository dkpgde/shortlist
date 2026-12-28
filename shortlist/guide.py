"""The guide for AI agents, and the skill that points them to it."""
import re
from pathlib import Path

from . import config
from .config import ConfigError

HERE = Path(__file__).parent
SKILLS = (".claude/skills", ".codex/skills")  # Claude Code, Codex; in the home folder


def guide(path=None):
    """The text of guide.md, with where this user's files are and the notes from the example list."""
    try:
        settings = config.load(path)
        where = "\n".join(f"- {name}: `{file.as_posix()}`" for name, file in (("List", settings.list), ("Archive", settings.archive), ("Settings", settings.path)))
    except ConfigError as error:
        where = f"{error}."
    notes = re.search(r"<!--.*?\n\n(.*?)\n-->", (HERE / "example/tasks.md").read_text(encoding="utf-8"), re.S)[1]
    return (HERE / "guide.md").read_text(encoding="utf-8").replace("{where}", where).replace("{notes}", notes)


def install_skill(folder=None):
    """Put the skill where the agents on this computer look for it, or into the given folder. Returns the paths."""
    folders = [Path(folder).expanduser()] if folder else [s for s in (Path.home() / s for s in SKILLS) if s.parent.exists()]
    if not folders:
        raise ConfigError("No Claude Code or Codex found. Name the skills folder of your agent: shortlist skill FOLDER")
    text, made = (HERE / "skill.md").read_text(encoding="utf-8"), []
    for skills in folders:
        path = skills / "shortlist" / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        made.append(path)
    return made

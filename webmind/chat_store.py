"""Local conversation storage, including the original timestamped snapshots."""
import json
import re
from textwrap import shorten
from datetime import datetime
from pathlib import Path

from webmind.research import parse_urls
from webmind import accounts as db

FOLDER = Path(__file__).resolve().parents[1] / "chat_logs"


def conversation_title(turn):
    candidate = turn.get("chat_title")
    if isinstance(candidate, str):
        candidate = re.sub(r"\[\d+\]|[*#`]", "", candidate)
        candidate = " ".join(candidate.split()).strip(' "“”?.!')
        if candidate:
            return shorten(candidate, width=58, placeholder="…") if " " in candidate[:57] else candidate[:58]

    # Existing logs can be displayed without sending old conversations to Gemini.
    topic = re.sub(r"^(?:what (?:is|are)|explain|tell me about|how (?:does|do))\s+",
                   "", turn["question"].strip(), flags=re.I).rstrip("?.!")
    if turn.get("comparison") or topic.lower().startswith(("summarize", "compare", "write three study")):
        titles = list(dict.fromkeys(s.get("title") for s in turn["sources"] if s.get("title")))
        if titles:
            topic = " vs ".join(titles[:2])
    topic = " ".join(topic.split()[:7]) or "New chat"
    return topic[0].upper() + topic[1:58]


def conversations():
    chats = []
    settings = chat_settings()
    if db.owner.get():
        rows = db.connection.get().execute(db.chats.select().where(db.chats.c.owner == db.owner.get()))
        for row in rows:
            chats.append(dict(id=row.id, date=datetime.fromtimestamp(row.updated), legacy=False,
                              history=row.data["turns"], urls=tuple(row.data["urls"])))
    for path in ([] if db.owner.get() else FOLDER.glob("chat_*.json")):
        try:
            data = json.loads(path.read_bytes())
            turns = data["turns"] if isinstance(data, dict) else data
            history = []
            for item in turns:
                if isinstance(item, list):
                    question, answer = item
                    item = dict(question=question, answer=answer, sources=[])
                if not all(isinstance(item[k], str) for k in ("question", "answer")):
                    raise ValueError
                for source in item["sources"]:
                    if not isinstance(source["excerpt"], str) or not parse_urls(source["url"]):
                        raise ValueError
                history.append(item)
            if not history:
                continue
            urls = data["urls"] if isinstance(data, dict) else [
                s["url"] for turn in history for s in turn["sources"]]
            urls = parse_urls("\n".join(urls))
            ident = path.stem[5:]
            legacy = isinstance(turns[0], list)
            date = (datetime.strptime(ident, "%Y-%m-%d_%H-%M-%S") if legacy
                    else datetime.fromtimestamp(path.stat().st_mtime))
            chats.append(dict(id=ident, date=date, history=history, urls=urls, legacy=legacy))
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            continue
    visible = []
    for chat in sorted(chats, key=lambda c: c["date"], reverse=True):
        turns = chat["history"]
        parent = next((c for c in visible if chat["legacy"] and c["legacy"]
                       and c["history"][:len(turns)] == turns), None)
        if parent:
            parent["snapshots"].append(chat["id"])
        else:
            chat["snapshots"] = []
            visible.append(chat)
    entries = [
        dict(chat, workspace=meta.get("workspace", "general"), title=meta.get("title") or conversation_title(chat["history"][0]), pinned=bool(meta.get("pinned")))
        for chat in visible if not (meta := settings.get(chat["id"], {})).get("deleted")
    ]
    return sorted(entries, key=lambda chat: chat["pinned"], reverse=True)



def save_chat(ident, urls, turns):
    if db.owner.get():
        return db.save(ident, urls, turns)
    FOLDER.mkdir(exist_ok=True)
    path = FOLDER / f"chat_{ident}.json"
    path.write_text(json.dumps(dict(urls=urls, turns=turns), ensure_ascii=False, indent=2),
                    encoding="utf-8")


def chat_settings():
    if db.owner.get():
        return db.connection.get().execute(db.select(db.users.c.settings).where(
            db.users.c.id == db.owner.get())).scalar_one()
    try:
        return json.loads((FOLDER / "settings.json").read_bytes())
    except FileNotFoundError:
        return {}


def update_chat(ident, **changes):
    settings = chat_settings()
    settings.setdefault(ident, {}).update(changes)
    write_settings(settings)


def write_settings(settings):
    if db.owner.get():
        db.connection.get().execute(db.users.update().where(db.users.c.id == db.owner.get())
                                    .values(settings=settings))
        return
    FOLDER.mkdir(exist_ok=True)
    pending = FOLDER / "settings.tmp"
    pending.write_text(json.dumps(settings, ensure_ascii=False), encoding="utf-8")
    pending.replace(FOLDER / "settings.json")


def delete_chat(chat):
    identifiers = [*chat["snapshots"], chat["id"]]
    for ident in identifiers:
        if db.owner.get():
            db.connection.get().execute(db.chats.delete().where(
                db.chats.c.owner == db.owner.get(), db.chats.c.id == ident))
        else:
            (FOLDER / f"chat_{ident}.json").unlink(missing_ok=True)
    settings = chat_settings()
    for ident in identifiers:
        settings.pop(ident, None)
    write_settings(settings)

def workspace_settings():
    """Seed existing installations once, including URLs from pre-workspace chats."""
    settings = chat_settings()
    if "_workspaces" not in settings:
        urls = list(dict.fromkeys(url for chat in conversations() for url in chat["urls"]))
        settings["_workspaces"] = {"general": {"name": "General", "urls": urls}}
        write_settings(settings)
    return settings


def add_sources(project, urls):
    project["urls"] = list(dict.fromkeys([*project["urls"], *urls]))

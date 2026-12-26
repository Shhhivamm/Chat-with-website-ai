"""Local API and production frontend for WebMind AI."""
import asyncio
import json
import os
from pathlib import Path
from queue import Queue
from threading import Thread
from contextvars import copy_context
from uuid import uuid4

from dotenv import dotenv_values, load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

load_dotenv(Path(__file__).resolve().parent / ".env")
from webmind import accounts, chat_store as store
from webmind.comparison import compare
from webmind.languages import Language
from webmind.exports import download
from webmind.crawler import CrawlError, crawl
from webmind.research import ask, build_index, chat_model, parse_urls

ROOT = Path(__file__).resolve().parent

app = FastAPI(title="WebMind AI")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])
app.middleware("http")(accounts.authenticate)
app.include_router(accounts.router)
accounts.metadata.create_all(accounts.engine)


def key():
    value = dotenv_values(ROOT / ".env").get("GOOGLE_API_KEY", os.getenv("GOOGLE_API_KEY"))
    if not value:
        raise HTTPException(400, "Set GOOGLE_API_KEY in .env.")
    return value


def find(ident):
    for chat in store.conversations():
        if chat["id"] == ident:
            return chat
    raise HTTPException(404, "Chat no longer available.")


@app.get("/api/chats")
def chats():
    with accounts.transaction():
        return store.conversations()


@app.get("/api/chats/{ident}/export/{fmt}")
def export_chat(ident: str, fmt: str):
    with accounts.transaction():
        chat = find(ident)
    return download(chat, fmt)


def workspace(settings, ident):
    project = settings["_workspaces"].get(ident)
    if project is None:
        raise HTTPException(404, "Workspace no longer exists. Reload to update the list.")
    return project


class ProjectName(BaseModel):
    name: str = Field(min_length=1, max_length=60)


def unique_name(settings, name, current=None):
    name = name.strip()
    if not name:
        raise HTTPException(400, "Enter a workspace name.")
    for ident, project in settings["_workspaces"].items():
        if ident != current and project["name"].casefold() == name.casefold():
            raise HTTPException(409, "That workspace name is already in use.")
    return name


@app.get("/api/workspaces")
def projects():
    with accounts.transaction():
        projects = store.workspace_settings()["_workspaces"]
        return [dict(id=ident, **project) for ident, project in projects.items()]


@app.post("/api/workspaces")
def create_workspace(data: ProjectName):
    with accounts.transaction():
        settings = store.workspace_settings()
        ident = uuid4().hex
        settings["_workspaces"][ident] = dict(name=unique_name(settings, data.name), urls=[])
        store.write_settings(settings)
        return {"id": ident}


@app.patch("/api/workspaces/{ident}")
def rename_workspace(ident: str, data: ProjectName):
    with accounts.transaction():
        settings = store.workspace_settings()
        workspace(settings, ident)["name"] = unique_name(settings, data.name, ident)
        store.write_settings(settings)


@app.delete("/api/workspaces/{ident}")
def remove_workspace(ident: str):
    if ident == "general":
        raise HTTPException(400, "Keep the default workspace.")
    with accounts.transaction():
        settings = store.workspace_settings()
        project = workspace(settings, ident)
        store.add_sources(workspace(settings, "general"), project["urls"])
        for meta in settings.values():
            if meta.get("workspace") == ident:
                meta["workspace"] = "general"
        del settings["_workspaces"][ident]
        store.write_settings(settings)


class SavedSource(BaseModel):
    url: str


@app.delete("/api/workspaces/{ident}/sources")
def forget_source(ident: str, data: SavedSource):
    with accounts.transaction():
        settings = store.workspace_settings()
        project = workspace(settings, ident)
        project["urls"] = [u for u in project["urls"] if u != data.url]
        store.write_settings(settings)


class Changes(BaseModel):
    workspace: str | None = None
    title: str | None = Field(None, max_length=100)
    pinned: bool | None = None
    position: int | None = Field(None, ge=0)
    feedback: str | None = Field(None, pattern="^(up|down)$")


@app.patch("/api/chats/{ident}")
def change(ident: str, data: Changes):
    with accounts.transaction():
        chat = find(ident)
        if data.workspace is not None:
            settings = store.workspace_settings()
            store.add_sources(workspace(settings, data.workspace), chat["urls"])
            settings.setdefault(ident, {})["workspace"] = data.workspace
            store.write_settings(settings)
        elif data.position is not None:
            if data.position >= len(chat["history"]):
                raise HTTPException(409, "Reload this chat.")
            chat["history"][data.position]["feedback"] = data.feedback
            store.save_chat(ident, chat["urls"], chat["history"])
        else:
            store.update_chat(ident, **data.model_dump(exclude_none=True))
        return find(ident)


@app.delete("/api/chats/{ident}")
def remove(ident: str):
    with accounts.transaction():
        store.delete_chat(find(ident))


class Pages(BaseModel):
    workspace: str = "general"
    urls: list[str] = Field(min_length=1)
    deep: bool = False
    limit: int = Field(5, ge=2, le=20)
    depth: int = Field(2, ge=1, le=4)
    refresh: bool = False

    def validated(self):
        try:
            urls = parse_urls("\n".join(self.urls))
            if not urls or (self.deep and len(urls) != 1):
                raise ValueError
            return urls
        except ValueError:
            raise HTTPException(400, "Enter one public URL for crawling or one URL per line.")


class Question(Pages):
    language: Language = "auto"
    comparison: bool = False
    ident: str | None = None
    question: str = Field(min_length=1)
    retry: int | None = Field(None, ge=0)


def stream(work):
    events = Queue()

    def emit(**event):
        events.put(json.dumps(event) + "\n")

    def run():
        # The Gemini SDK creates async clients even for synchronous operations.
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            work(emit)
        except CrawlError as error:
            emit(error=str(error))
        except Exception as error:
            code = getattr(error.__cause__ or error, "code", None)
            if code == 429:
                emit(error="Gemini rate limit reached. Check your quota or retry later.")
            elif code in (401, 403) or "API_KEY_INVALID" in str(error):
                emit(error="Check your Gemini API key and permissions.")
            else:
                emit(error=f"Request failed ({type(error).__name__}). Check the pages and Gemini settings.")
        finally:
            loop.close()
            events.put(None)

    Thread(target=copy_context().run, args=(run,), daemon=True).start()
    return StreamingResponse(iter(events.get, None), media_type="application/x-ndjson")


@app.post("/api/pages")
def pages(data: Pages):
    seeds, token = data.validated(), key()
    with accounts.transaction():
        workspace(store.workspace_settings(), data.workspace)

    def work(emit):
        documents = None
        skipped = 0
        if data.deep:
            documents, skipped = crawl(seeds[0], data.limit, data.depth, lambda s: emit(status=s))
        urls = list(documents or seeds)
        emit(status=f"Opening {len(urls)} page(s)…")
        index = build_index(urls, token, refresh=data.refresh, pages=documents, check_now=True)
        if index.notice:
            emit(notice=index.notice)
        with accounts.transaction():
            settings = store.workspace_settings()
            store.add_sources(workspace(settings, data.workspace), urls)
            store.write_settings(settings)
        emit(urls=urls, skipped=skipped)

    return stream(work)


generations: dict[tuple[str | None, str], asyncio.Task] = {}


@app.post("/api/generations/{generation}/stop")
async def stop_generation(generation: str):
    task = generations.get((accounts.owner.get(), generation))
    return {"stopped": bool(task and task.cancel())}


def open_index(urls, token):
    # The embedding SDK initializes async clients even during synchronous loading.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        return build_index(urls, token)
    finally:
        loop.close()
        asyncio.set_event_loop(None)


@app.post("/api/ask")
def answer(data: Question):
    urls, token = data.validated(), key()
    with accounts.transaction():
        workspace(store.workspace_settings(), data.workspace)
        chat = find(data.ident) if data.ident else None
        if chat and chat["workspace"] != data.workspace:
            raise HTTPException(409, "This chat belongs to another workspace.")
    turns = chat["history"] if chat else []
    if chat and chat["urls"] and urls != chat["urls"]:
        raise HTTPException(409, "Start a new chat for these pages.")
    if data.retry is not None and data.retry >= len(turns):
        raise HTTPException(400, "Choose an existing answer.")

    comparison = data.comparison if data.retry is None else turns[data.retry].get("comparison")
    if comparison and len(urls) < 2:
        raise HTTPException(400, "Load at least two pages to compare.")

    generation = uuid4().hex

    async def generate(events):
        index = await asyncio.to_thread(open_index, urls, token)
        if index.notice:
            events.put_nowait({"notice": index.notice})
        question = data.question if data.retry is None else turns[data.retry]["question"]
        if comparison:
            events.put_nowait({"status": "Comparing evidence across pages…"})
            return await compare(index, chat_model(token), urls, question, language=data.language)
        return await ask(index, chat_model(token), turns[:data.retry], question,
                         preview=lambda text: events.put_nowait({"preview": text}), language=data.language)

    async def body():
        events = asyncio.Queue()
        task = asyncio.create_task(generate(events))
        generations[accounts.owner.get(), generation] = task
        task.add_done_callback(lambda _: events.put_nowait(None))
        try:
            while (event := await events.get()) is not None:
                yield json.dumps(event) + "\n"
            if task.cancelled():
                yield '{"stopped":true}\n'
                return
            result = task.result()
            yield json.dumps(commit(result)) + "\n"
        except Exception as error:
            code = getattr(error.__cause__ or error, "code", None)
            message = ("Gemini rate limit reached. Check your quota or retry later." if code == 429
                       else f"Request failed ({type(error).__name__}). Check the pages and Gemini settings.")
            yield json.dumps({"error": message}) + "\n"
        finally:
            generations.pop((accounts.owner.get(), generation), None)
            task.cancel()
            if task.done() and not task.cancelled():
                task.exception()

    def commit(result):
        with accounts.transaction():
            settings = store.workspace_settings()
            if data.workspace not in settings["_workspaces"]:
                return {"error": "Workspace removed. Reload to continue."}
            if chat and (find(chat["id"])["history"] != turns or
                         settings.get(chat["id"], {}).get("workspace", "general") != data.workspace):
                return {"error": "This chat changed in another tab. Reload before retrying."}
            if turns:
                result.pop("chat_title", None)
                if data.retry == 0:
                    result["chat_title"] = store.conversation_title(turns[0])
            else:
                result["chat_title"] = store.conversation_title(result)
            if data.retry is None:
                turns.append(result)
            else:
                turns[data.retry] = result
            ident = chat["id"] if chat and not chat["legacy"] else uuid4().hex
            if not chat or chat["legacy"]:
                settings.setdefault(ident, {})["workspace"] = data.workspace
                store.add_sources(workspace(settings, data.workspace), urls)
                store.write_settings(settings)
            store.save_chat(ident, urls, turns)
        return {"ident": ident}

    return StreamingResponse(body(), media_type="application/x-ndjson",
                             headers={"X-Generation-ID": generation})


app.mount("/", StaticFiles(directory=ROOT / "frontend" / "dist", html=True, check_dir=False))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)

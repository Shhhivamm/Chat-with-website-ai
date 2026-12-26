import asyncio
import unittest
from unittest.mock import Mock, patch, AsyncMock
from langchain_core.documents import Document
from fastapi.testclient import TestClient
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from app import app
from webmind import chat_store
from webmind.research import ask


class ChatTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.index = Mock()
        self.index.similarity_search.return_value = [
            Document(page_content=text, metadata={"source": "https://example.org"})
            for text in ("First passage", "Second passage")]
        self.model = Mock(ainvoke=AsyncMock())

    async def test_bad_source(self):
        self.model.ainvoke.return_value.content = '[{"text":"No","sources":[3]}]'
        with self.assertRaises(ValueError):
            await ask(self.index, self.model, [], "Question")

    async def test_memory_limit(self):
        self.model.ainvoke.side_effect = [Mock(content="query"), Mock(content="[]")]
        history = [{"question":str(i), "answer":"old" if i == 0 else "recent"} for i in range(6)]
        result = await ask(self.index, self.model, history, "next")
        self.assertEqual(result["sources"], [])
        for call in self.model.ainvoke.call_args_list:
            self.assertNotIn("old", call.args[0])
            self.assertIn("recent", call.args[0])


class ApiTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        for target, value in (("webmind.chat_store.FOLDER", self.folder),
                              ("app.key", lambda: "test")):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(app)
        self.urls = ["https://example.org"]

    @patch("app.build_index")
    def test_pages(self, build):
        build.return_value.notice = ""
        response = self.client.post("/api/pages", json={"urls": self.urls})
        self.assertEqual(json.loads(response.text.splitlines()[-1])["urls"], self.urls)
        build.assert_called_once()
        self.assertEqual(self.client.post("/api/pages", json={"urls":["invalid"]}).status_code,400)

    @patch("app.chat_model")
    @patch("app.build_index")
    def test_stream_and_edit(self, build, model):
        build.return_value.notice = ""
        build.return_value.similarity_search.return_value = [
            Document(page_content="Evidence", metadata={"source":self.urls[0], "title":"Site"})]
        async def chunks(prompt, **kwargs):
            yield Mock(content='{"paragraphs":[{"text":"Fact')
            yield Mock(content='.","sources":[1]}],"questions":["Why?"],"chat_title":"Understanding the Evidence"}')
        model.return_value.astream = chunks
        payload = {"urls":self.urls,"question":"What?"}
        result = self.client.post("/api/ask", json=payload)
        events = [json.loads(line) for line in result.text.splitlines()]
        self.assertEqual(events[0]["preview"], "Fact")
        ident = events[-1]["ident"]
        self.assertEqual(self.client.get("/api/chats").json()[0]["title"], "Understanding the Evidence")
        path = "/api/chats/" + ident
        self.client.post("/api/ask", json=dict(payload,ident=ident,retry=0))
        chat = self.client.patch(path,json={"pinned":True,"title":"Demo"}).json()
        self.client.post("/api/ask", json=dict(payload,ident=ident,retry=0))
        self.assertEqual(self.client.get("/api/chats").json()[0]["title"], "Demo")
        self.assertTrue(chat["pinned"])
        self.assertEqual(chat["title"],"Demo")
        self.assertEqual(len(chat["history"]),1)
        self.assertEqual(chat["history"][0]["sources"][0]["excerpt"],"Evidence")
        self.client.patch(path,json={"position":0,"feedback":"up"})
        self.assertEqual(self.client.get("/api/chats").json()[0]["history"][0]["feedback"],"up")
        self.client.delete(path)
        self.assertFalse(chat_store.conversations())

    def test_legacy(self):
        for n in (1,2):
            path = self.folder / f"chat_2025-07-07_20-43-0{n}.json"
            path.write_text(json.dumps([["Old","Answer"],["Next","More"]][:n]))
        chat, = self.client.get("/api/chats").json()
        self.assertEqual(len(chat["history"]),2)
        self.client.delete("/api/chats/" + chat["id"])
        self.assertFalse(chat_store.conversations())

    @patch("app.build_index")
    def test_workspaces(self, build):
        build.return_value.notice = ""
        chat_store.save_chat("old", self.urls, [dict(question="Topic", answer="Answer", sources=[])])
        api = "/api/workspaces"
        self.assertEqual(self.client.get(api).json()[0]["urls"], self.urls)
        project = self.client.post(api, json={"name": "Research"}).json()["id"]
        self.assertEqual(self.client.post(api, json={"name":" research "}).status_code, 409)
        self.client.patch(api+"/"+project, json={"name":"New name"})
        extra = "https://example.org/new"
        self.client.post("/api/pages", json={"urls":[extra], "workspace":project})
        general, research = self.client.get(api).json()
        self.assertEqual(general["urls"], self.urls)
        self.assertEqual(research["name"], "New name")
        self.assertEqual(research["urls"], [extra])
        self.client.patch("/api/chats/old", json={"workspace":project})
        self.assertEqual(self.client.get("/api/chats").json()[0]["workspace"],project)
        self.assertEqual(self.client.post("/api/ask", json={
            "urls":self.urls,"ident":"old","question":"More?"}).status_code,409)
        self.client.request("DELETE",api+"/"+project+"/sources",json={"url":self.urls[0]})
        self.assertEqual(self.client.get("/api/chats").json()[0]["urls"], self.urls)
        self.client.delete(api+"/"+project)
        self.assertEqual(self.client.get("/api/chats").json()[0]["workspace"],"general")
        self.assertIn(extra,self.client.get(api).json()[0]["urls"])

class CancellationTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_during_model_stream(self):
        from app import Question, answer, stop_generation, generations
        closed = asyncio.Event()

        async def chunks(prompt, **kwargs):
            try:
                yield Mock(content='{"paragraphs":[{"text":"Partial')
                await asyncio.Event().wait()
            finally:
                closed.set()

        with TemporaryDirectory() as tmp, patch.object(chat_store, "FOLDER", Path(tmp)), \
                patch("app.key", return_value="test"), patch("app.open_index") as index, \
                patch("app.chat_model") as model, patch("app.store.save_chat") as save:
            model.return_value.astream = chunks
            index.return_value.notice = ""
            index.return_value.similarity_search.return_value = []
            response = answer(Question(urls=["https://example.org"], question="Test"))
            ident = response.headers["X-Generation-ID"]
            iterator = response.body_iterator
            self.assertEqual(json.loads(await anext(iterator))["preview"], "Partial")
            self.assertTrue((await stop_generation(ident))["stopped"])
            self.assertEqual([json.loads(line) async for line in iterator], [{"stopped":True}])
            self.assertTrue(closed.is_set())
            self.assertNotIn(ident, generations)
            save.assert_not_called()

class ComparisonTests(unittest.TestCase):
    def test_column_specific_citations(self):
        from webmind.comparison import table_turn
        urls = ["https://example.org/a", "https://example.org/b"]
        pages = [[Document(page_content=url, metadata={"source": url})] for url in urls]
        result = table_turn("Compare", urls, pages, {"rows": [
            {"topic": "Scope", "cells": [{"text": "One", "passage": 1},
                                         {"text": "Two", "passage": 1}]},
            {"topic": "Cost", "cells": [None, {"text": "Unknown", "passage": 8}]}
        ]})
        self.assertIn("One [1] | Two [2]", result["answer"])
        self.assertEqual([s["url"] for s in result["sources"]], urls)
        self.assertEqual(result["answer"].count("No evidence found"), 2)

class IndexRefreshTests(unittest.TestCase):
    def test_revalidation_and_failure_recovery(self):
        from webmind import research
        url = "https://example.org"
        store = Mock()
        store.get.return_value = {"ids": ["chunk"]}
        first = Document(page_content="First version")
        same = Document(page_content="First   version")
        changed = Document(page_content="Second version")
        with TemporaryDirectory() as tmp, patch.object(research, "INDEX_DIR", Path(tmp)), \
                patch.object(research, "_fetch") as fetch, patch.object(research, "time") as clock:
            def load(page=None, check=False):
                return research._index_page(store, url, "model", False, page, check)

            clock.return_value = 1000
            original, status = load(first)
            self.assertEqual(status, "new")
            self.assertEqual(load(), (original, "cached"))
            fetch.assert_not_called()
            clock.return_value += research.CHECK_INTERVAL
            fetch.return_value = (same, {"etag": "v1"})
            self.assertEqual(load(), (original, "unchanged"))
            store.add_documents.assert_called_once()
            current, status = load(changed, True)
            self.assertEqual(status, "updated")
            self.assertNotEqual(original, current)
            fetch.side_effect = TimeoutError
            self.assertEqual(load(check=True), (current, "stale"))
            store.add_documents.side_effect = RuntimeError
            self.assertEqual(load(first, True), (current, "stale"))
            self.assertEqual(load(), (current, "cached"))

class LanguageTests(unittest.IsolatedAsyncioTestCase):
    async def test_hindi_fallback_and_prompt(self):
        index = Mock()
        index.similarity_search.return_value = []
        model = Mock(ainvoke=AsyncMock(return_value=Mock(content='{"paragraphs":[]}')))
        turn = await ask(index, model, [], "What is this?", language="hi")
        self.assertIn("Devanagari", model.ainvoke.call_args.args[0])
        self.assertIn("स्रोतों", turn["answer"])

    async def test_hinglish_comparison(self):
        from webmind.comparison import compare
        index = Mock()
        index.search_pages.return_value = [[], []]
        model = Mock(ainvoke=AsyncMock(return_value=Mock(
            content='{"rows":[{"topic":"Price","cells":[null,null]}]}')))
        result = await compare(index, model, ["https://example.com","https://example.org"],
                               "Compare prices", language="hinglish")
        self.assertIn("Hinglish", model.ainvoke.call_args.args[0])
        self.assertEqual(result["answer"].count("Jaankari nahi mili"), 2)

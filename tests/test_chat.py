import unittest
from unittest.mock import Mock, patch
from langchain_core.documents import Document
from fastapi.testclient import TestClient
from pathlib import Path
from tempfile import TemporaryDirectory
import json

from app import app
from webmind import chat_store
from webmind.research import ask


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.index = Mock()
        self.index.similarity_search.return_value = [
            Document(page_content=text, metadata={"source": "https://example.org"})
            for text in ("First passage", "Second passage")]
        self.model = Mock()

    def test_bad_source(self):
        self.model.invoke.return_value.content = '[{"text":"No","sources":[3]}]'
        with self.assertRaises(ValueError):
            ask(self.index, self.model, [], "Question")

    def test_memory_limit(self):
        self.model.invoke.side_effect = [Mock(content="query"), Mock(content="[]")]
        history = [{"question":str(i), "answer":"old" if i == 0 else "recent"} for i in range(6)]
        result = ask(self.index, self.model, history, "next")
        self.assertEqual(result["sources"], [])
        for call in self.model.invoke.call_args_list:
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
        response = self.client.post("/api/pages", json={"urls": self.urls})
        self.assertEqual(json.loads(response.text.splitlines()[-1])["urls"], self.urls)
        build.assert_called_once()
        self.assertEqual(self.client.post("/api/pages", json={"urls":["invalid"]}).status_code,400)

    @patch("app.chat_model")
    @patch("app.build_index")
    def test_stream_and_edit(self, build, model):
        build.return_value.similarity_search.return_value = [
            Document(page_content="Evidence", metadata={"source":self.urls[0], "title":"Site"})]
        model.return_value.stream.return_value = [
            Mock(content='{"paragraphs":[{"text":"Fact'),
            Mock(content='.","sources":[1]}],"questions":["Why?"]}')]
        payload = {"urls":self.urls,"question":"What?"}
        result = self.client.post("/api/ask", json=payload)
        events = [json.loads(line) for line in result.text.splitlines()]
        self.assertEqual(events[0]["preview"], "Fact")
        ident = events[-1]["ident"]
        path = "/api/chats/" + ident
        self.client.post("/api/ask", json=dict(payload,ident=ident,retry=0))
        chat = self.client.patch(path,json={"pinned":True,"title":"Demo"}).json()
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

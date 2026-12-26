import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from app import app
from webmind import accounts, chat_store


class AccountsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        engine = create_engine("sqlite:///" + (Path(temp.name) / "test.db").as_posix())
        self.addCleanup(engine.dispose)
        accounts.metadata.create_all(engine)
        for target, value in [(accounts, {"engine":engine,"required":True,"attempts":{}}),
                              (chat_store, {"FOLDER":Path(temp.name)})]:
            patcher = patch.multiple(target, **value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = TestClient(app)
        self.credentials = {"email":"alice@example.org","password":"example-test-password"}

    def test_login_and_isolation(self):
        first = self.client
        self.assertEqual(first.get("/api/chats").status_code,401)
        self.assertEqual(first.post("/api/account/register", json=self.credentials).status_code,200)
        project = first.post("/api/workspaces",json={"name":"Personal"}).json()["id"]
        urls = ["https://example.org/"]
        with patch("app.key",return_value="test"), patch("app.build_index") as build:
            build.return_value.notice = ""
            self.assertIn("urls",first.post("/api/pages",json={"urls":urls,"workspace":project}).text)
            with patch("app.ask",return_value={"question":"test","answer":"private","sources":[]}), patch("app.chat_model"):
                result = first.post("/api/ask",json={"urls":urls,"workspace":project,"question":"test"})
                ident = json.loads(result.text.splitlines()[-1])["ident"]
        other = TestClient(app)
        other.post("/api/account/register",json=dict(self.credentials,email="bob@example.org"))
        self.assertEqual(other.get("/api/chats").json(),[])
        self.assertEqual(len(other.get("/api/workspaces").json()),1)
        path = "/api/chats/"+ident
        self.assertEqual(other.get(path+"/export/md").status_code,404)
        self.assertEqual(other.delete(path).status_code,404)
        self.assertEqual(other.patch(path,json={"title":"Other"}).status_code,404)
        self.assertEqual(first.post("/api/account/logout").status_code,200)
        self.assertEqual(first.get("/api/chats").status_code,401)
        self.assertEqual(first.post("/api/account/login",json=self.credentials).status_code,200)
        self.assertEqual(first.get("/api/workspaces").json()[1]["urls"],urls)
        self.assertEqual(first.get("/api/chats").json()[0]["workspace"],project)
        self.assertFalse(list(chat_store.FOLDER.glob("chat_*.json")))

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

    @patch.object(accounts, "GOOGLE_CLIENT_ID", "test-client")
    @patch.object(accounts.id_token, "verify_oauth2_token")
    def test_google_session(self, verify):
        def sign_in():
            return self.client.post("/api/account/google", json={"credential": "test-token"},
                                    headers={"X-WebMind-User": "local"})

        def prepare():
            profile = self.client.get("/api/account").json()
            self.assertEqual(profile["googleClientId"], "test-client")
            verify.return_value = dict(sub="abc", email=self.credentials["email"],
                                       email_verified=True, nonce=profile["googleNonce"])

        prepare()
        verify.side_effect = ValueError()
        self.assertEqual(sign_in().status_code, 401)
        verify.side_effect = None
        verify.return_value["email_verified"] = False
        self.assertEqual(sign_in().status_code, 401)
        verify.return_value.update(email_verified=True, nonce="wrong")
        self.assertEqual(sign_in().status_code, 401)
        prepare()
        ident = sign_in().json()["id"]
        self.assertEqual(verify.call_args.args[2], "test-client")
        self.assertEqual(self.client.get("/api/account").json()["user"]["id"], ident)
        self.client.post("/api/account/logout")
        self.assertEqual(sign_in().status_code, 403)
        self.assertEqual(self.client.post("/api/account/login", json=self.credentials).status_code, 401)
        prepare()
        verify.return_value["sub"] = "other"
        self.assertEqual(sign_in().status_code, 409)
        verify.return_value.update(sub="abc", email="changed@example.org")
        self.assertEqual(sign_in().json()["id"], ident)

    @patch.object(accounts, "GOOGLE_CLIENT_ID", "")
    def test_google_disabled(self):
        self.assertNotIn("googleClientId", self.client.get("/api/account").json())
        result = self.client.post("/api/account/google", json={"credential": "test"})
        self.assertEqual(result.status_code, 503)

    @patch.object(accounts, "demo_enabled", True)
    def test_live_demo(self):
        def start(client):
            return client.post("/api/account/demo", headers={"X-WebMind-User": "local"})

        first = self.client
        ident = start(first).json()["id"]
        self.assertTrue(first.get("/api/account").json()["user"]["demo"])
        self.assertEqual(start(first).status_code, 409)
        urls = first.get("/api/workspaces").json()[0]["urls"]
        self.assertEqual(len(urls), 2)
        with patch("app.key", return_value="test"), patch("app.chat_model"), \
                patch("app.open_index") as index, patch("app.ask") as ask:
            index.return_value.notice = ""
            ask.return_value = dict(question="custom question", answer="generated", sources=[])
            result = first.post("/api/ask", json={"question": "custom question", "urls": urls})
            self.assertIn("ident", result.text)
            ask.assert_called_once()
        self.assertEqual(len(first.get("/api/chats").json()), 1)
        second = TestClient(app)
        self.assertNotEqual(start(second).json()["id"], ident)
        self.assertEqual(second.get("/api/chats").json(), [])
        first.post("/api/account/logout")
        self.assertEqual(first.get("/api/chats").status_code, 401)
        with accounts.engine.connect() as db:
            self.assertIsNone(db.scalar(accounts.users.select().where(accounts.users.c.id == ident)))
            self.assertIsNone(db.scalar(accounts.chats.select().where(accounts.chats.c.owner == ident)))
        with patch.object(accounts, "time", return_value=accounts.time()+3601):
            self.assertIsNone(second.get("/api/account").json()["user"])
            start(first)
            with accounts.engine.connect() as db:
                self.assertEqual(len(db.execute(accounts.users.select()).all()), 1)

    @patch.object(accounts, "demo_enabled", True)
    def test_demo_upgrade_keeps_research(self):
        other = TestClient(app)
        other.post("/api/account/register", json=self.credentials)
        c = self.client
        demo = c.post("/api/account/demo", headers={"X-WebMind-User": "local"}).json()["id"]
        old_cookie = c.cookies[accounts.COOKIE]
        project = c.post("/api/workspaces", json={"name": "Planets"}).json()["id"]
        urls = ["https://example.org/"]
        with patch("app.key", return_value="test"), patch("app.build_index") as build:
            build.return_value.notice = ""
            c.post("/api/pages", json={"workspace": project, "urls": urls})
            with patch("app.ask", return_value=dict(question="Orbit?", answer="Answer", sources=[])), patch("app.chat_model"):
                c.post("/api/ask", json={"workspace": project, "urls": urls, "question": "Orbit?"})
        chats = c.get("/api/chats").json()
        projects = c.get("/api/workspaces").json()
        self.assertEqual(chats[0]["workspace"], project)
        self.assertEqual(projects[1]["urls"], urls)
        headers = {"X-WebMind-User": demo}
        path = "/api/account/register"
        data = dict(self.credentials, upgrade=True)
        self.assertEqual(c.post(path, json=data, headers=headers).status_code, 409)
        self.assertEqual(c.get("/api/chats").json(), chats)
        self.assertEqual(other.get("/api/chats").json(), [])
        data["email"] = "new@example.org"
        self.assertEqual(c.post(path, json=data).status_code, 409)
        self.assertEqual(c.post(path, json=data, headers=headers).status_code, 200)
        self.assertIsNone(accounts.identity(old_cookie))
        self.assertFalse(c.get("/api/account").json()["user"]["demo"])
        c.post("/api/account/logout")
        self.assertEqual(c.post(path, json=data, headers=headers).status_code, 409)
        data.pop("upgrade")
        self.assertEqual(c.post("/api/account/login", json=data).status_code, 200)
        self.assertEqual(c.get("/api/chats").json(), chats)
        self.assertEqual(c.get("/api/workspaces").json(), projects)

    @patch.object(accounts, "demo_enabled", True)
    @patch.object(accounts, "GOOGLE_CLIENT_ID", "client")
    @patch.object(accounts.id_token, "verify_oauth2_token")
    def test_demo_google_upgrade(self, verify):
        c = self.client
        demo = c.post("/api/account/demo", headers={"X-WebMind-User": "local"}).json()["id"]
        projects = c.get("/api/workspaces").json()
        verify.return_value = dict(sub="new", email="new@example.org", email_verified=True,
                                   nonce=c.get("/api/account").json()["googleNonce"])
        result = c.post("/api/account/google", headers={"X-WebMind-User": demo},
                        json={"credential": "test", "upgrade": True})
        self.assertEqual(result.status_code, 200)
        self.assertFalse(c.get("/api/account").json()["user"]["demo"])
        self.assertEqual(c.get("/api/workspaces").json(), projects)

    @patch.object(accounts, "demo_enabled", False)
    def test_disabled_demo(self):
        self.assertFalse(self.client.get("/api/account").json()["demoEnabled"])
        self.assertEqual(self.client.post("/api/account/demo").status_code, 403)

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

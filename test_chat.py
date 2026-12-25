import unittest
from unittest.mock import Mock, patch
from langchain_core.documents import Document
from streamlit.testing.v1 import AppTest
from research import ask


class ChatTests(unittest.TestCase):
    @patch.dict("os.environ", GOOGLE_API_KEY="stale")
    @patch("dotenv.dotenv_values", return_value={"GOOGLE_API_KEY": "fresh"})
    @patch("research.build_index", return_value=Mock())
    def test_key_refresh(self, build, config):
        app = AppTest.from_file("app.py", default_timeout=30).run()
        app.text_area[0].input("https://example.org")
        config.return_value = {"GOOGLE_API_KEY": "updated"}
        app.sidebar.button[0].click().run()
        build.assert_called_once_with(("https://example.org",), "updated")

    @patch.dict("os.environ", GOOGLE_API_KEY="test")
    def test_streamlit_sdk_initialization(self):
        # Exercise real client initialization on the Streamlit worker, offline.
        page = Document(page_content="Example", metadata={"source": "https://example.org"})
        from tempfile import TemporaryDirectory
        from pathlib import Path
        with TemporaryDirectory() as tmp, patch("research.WebBaseLoader.load", return_value=[page]), \
                patch("research.Chroma") as store, patch("research.INDEX_DIR", Path(tmp)):
            app = AppTest.from_file("app.py", default_timeout=30).run()
            app.text_area[0].input("https://example.org")
            app.sidebar.button[0].click().run()
            self.assertFalse(app.error)
            self.assertFalse(app.exception)
            store.assert_called_once()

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

    @patch.dict("os.environ", GOOGLE_API_KEY="test")
    @patch("pathlib.Path.write_text")
    def test_chat(self, save):
        answer = Mock(content='[{"text":"Python","sources":[2]}]')
        self.model.stream.return_value = [answer]
        self.model.invoke.return_value = Mock(content="Python history")
        with patch("research.build_index", return_value=self.index), patch("research.chat_model", return_value=self.model):
            app = AppTest.from_file("app.py", default_timeout=30).run()
            self.assertTrue(app.chat_input[0].disabled)
            app.text_area[0].input("https://example.org")
            app.sidebar.button[0].click().run()
            app.chat_input[0].set_value("Language?").run()
            self.assertEqual(app.text[0].value, "Second passage")
            self.assertEqual(app.session_state["history"][0]["answer"], "Python [1]")
            app.chat_input[0].set_value("Its history?").run()
            self.index.similarity_search.assert_called_with("Python history", k=6)
            app.run()
            self.assertEqual(save.call_count, 2)
            app.sidebar.button[1].click().run()
            self.assertFalse(app.session_state["history"])
            app.button(key="short_text").click().run()
            self.assertTrue(app.session_state["history"])
            app.text_area[0].input("https://example.net")
            app.sidebar.button[0].click().run()
            self.assertFalse(app.session_state["history"])
            self.assertFalse(app.exception)

    @patch.dict("os.environ", GOOGLE_API_KEY="test")
    def test_history(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import chat_store
        with TemporaryDirectory() as tmp, patch.object(chat_store, "FOLDER", Path(tmp)), \
                patch("research.build_index", return_value=self.index) as build, \
                patch("research.chat_model", return_value=self.model):
            for n in (1, 2):
                (Path(tmp) / f"chat_2025-07-07_20-43-0{n}.json").write_text(
                    '[["Old","Answer"]]' if n == 1 else '[["Old","Answer"],["Next","More"]]')
            chat_store.save_chat("saved", ["https://example.org"],
                                 [dict(question="Topic", answer="Facts", sources=[])])
            self.assertEqual(len(chat_store.conversations()), 2)
            app = AppTest.from_file("app.py", default_timeout=30).run()
            app.button(key="open_2025-07-07_20-43-02").click().run()
            self.assertEqual(len(app.session_state["history"]), 2)
            self.assertTrue(app.chat_input[0].disabled)
            app.text_input[0].input("Facts").run()
            self.assertFalse(any(b.label == "Old" for b in app.button))
            app.button(key="open_saved").click().run()
            self.assertEqual(app.text_area[0].value, "https://example.org")
            build.assert_not_called()
            self.model.invoke.side_effect = [Mock(content="query"), Mock(content="[]")]
            self.model.stream.return_value = [Mock(content="[]")]
            app.chat_input[0].set_value("More?").run()
            build.assert_called_once()
            self.assertFalse(app.exception)
            self.assertEqual(len(chat_store.conversations()[0]["history"]), 2)

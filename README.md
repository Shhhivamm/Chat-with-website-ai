# WebMind AI

Run locally with Python 3.12 and a GOOGLE_API_KEY in .env. Use trusted public pages only. The server fetches submitted URLs and sends page content and questions to Google.

    python -m pip install -r requirement.txt
    python -m streamlit run app.py --server.address localhost

Load one URL per line. Changing the list starts a new chat. Follow-ups use up to five previous exchanges. Each answer numbers its own cited passages. Open the expander to check excerpts against the linked pages. Summaries cover retrieved passages only.

New chat resets session memory. Local JSON logs in chat_logs include questions, answers and excerpts and remain until deleted. Logs are not reloaded automatically.

Optional environment overrides are GEMINI_MODEL and EMBEDDING_MODEL. Run offline tests with python -m unittest test_chat.


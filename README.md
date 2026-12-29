# WebMind AI

WebMind AI lets you ask questions about public websites and check the passages behind each answer. Load a single article, follow links across a site, or compare several pages side by side. Click a numbered citation to read the saved excerpt and open the original page.

## Features

| Feature | What you can do |
| --- | --- |
| Website chat | Ask questions, summarize pages, explain key concepts, or generate study questions. |
| Deep crawl | Start from one URL and follow links on the same origin. Set a limit of 2–20 pages and a depth of 1–4 links. |
| Website comparison | Compare the loaded pages in a table with a column for each page and citations in individual cells. |
| Interactive citations | Open a side panel with the passage, page title when available, domain, and original link. |
| Conversational memory | Ask follow-ups that refer to earlier answers. WebMind uses up to five recent exchanges to clarify your question. |
| Answer controls | Watch answers stream, stop generation, regenerate a response, copy it, or rate it. |
| Export conversations | Choose **Export** in the chat header or Recents menu to download a PDF, Markdown or plain text file with numbered source links and passages. |
| Saved conversations | Search questions and answers, reopen chats, and pin, rename, or delete conversations. Gemini suggests a title after the first exchange. |
| Persistent indexing | Reuse indexed pages across chats and restarts. Loading websites checks for changes automatically. Before a question, WebMind checks pages last verified at least 15 minutes ago. It uses HTTP validators when available and compares normalized text and titles before embedding. **Force re-index** rebuilds even unchanged pages. Checks run on use, with no background polling. Older indexes rebuild once to establish a baseline. |

## How it works

WebMind AI uses **retrieval-augmented generation (RAG)**. It searches the pages you selected for relevant passages and sends those passages to Gemini along with your question.

[![WebMind AI architecture showing the browser, React interface, FastAPI server, website ingestion, retrieval, and external services](docs/webmind-architecture.png)](docs/webmind-architecture.png)

*Click the diagram to view it at full size. The smaller package labels are part of the supplied illustration. The steps below describe the implementation in this repository.*

1. **Collect pages.** The React client sends URLs to FastAPI. In deep crawl mode, the crawler checks robots.txt, follows same-origin links breadth-first, and skips duplicate links and unsupported content.
2. **Build the index.** LangChain splits page text into passages of up to 1,000 characters with up to 150 characters of overlap. Gemini converts each passage into a numerical vector called an embedding. Chroma stores the vectors, text, and source metadata locally.
3. **Find evidence.** For follow-ups, Gemini uses recent conversation history to turn the question into a standalone search query. WebMind retrieves up to six matching passages across the active pages. For comparisons, it retrieves up to four passages **per page** so each source gets considered.
4. **Generate and cite.** Gemini returns an answer with references to the retrieved passages. WebMind checks the passage numbers and turns them into clickable citations. A comparison cell with no valid supporting passage displays **No evidence found**.
5. **Save the conversation.** Completed answers, questions, excerpts, and source URLs are saved together. Reopening a chat restores the conversation and reuses available indexes for subsequent questions.

## Run locally

Use Python 3.12, Node.js 22 with npm, and a Google Gemini API key. Run these commands from the project root in Windows PowerShell.

### 1. Install dependencies and build the interface

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirement.txt
Push-Location frontend
npm.cmd ci
npm.cmd run build
Pop-Location
```

### 2. Configure Gemini

Create a file named `.env` in the project root and set your API key.

```dotenv
GOOGLE_API_KEY=your_gemini_api_key
```

The optional variables `GEMINI_MODEL` and `EMBEDDING_MODEL` override the defaults in [webmind/research.py](webmind/research.py).

### 3. Start WebMind AI

```powershell
.\.venv\Scripts\python.exe app.py
```

Open [WebMind AI](http://127.0.0.1:8000). FastAPI serves both the compiled frontend and the API. Press **Ctrl+C** in the terminal to stop the server.

## Accounts and storage

### Live demo

**Try Demo** signs visitors into separate one-hour accounts with two NASA links ready for questions. The dashboard starts with zero chats. Questions, comparisons and website indexing use the regular backend and the server's Gemini quota. Demo visitors can load their own public URLs. Avoid entering private information.

Before the hour ends, select **Sign up** on the demo dashboard or in the chat header. Register with a new email and password or a new Google identity if enabled. Your chats, citations, saved URLs and workspaces carry over to your permanent account. Existing accounts cannot be merged. If registration fails, you can retry while the demo is active.

**Exit demo** in the account menu deletes that account's projects and chats. Expired demo records are cleaned up at the next successful sign-in. Website indexes use the same disk cache as other accounts.

The demo is enabled by default, including when regular accounts are required. Set `WEBMIND_DEMO=0` and restart the server to disable new demo sessions. Demo research requests are limited to 15 per minute per client IP per server process. Configure provider quotas before public deployment.

### Enable Google sign-in

1. In [Google Cloud](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid), configure the consent screen and create an OAuth client of type **Web application**. Add test users if your app is in testing.
2. Under **Authorized JavaScript origins**, add `http://localhost` and `http://localhost:8000`. Add `http://localhost:5173` if you run Vite. Use the matching hostname and port in your browser. For deployment, add the exact HTTPS origin. The popup flow needs no redirect URI.
3. Add `GOOGLE_CLIENT_ID=your-client-id.apps.googleusercontent.com` to the root `.env` and restart FastAPI. This is separate from the Gemini API key. No OAuth client secret is needed.
4. Open **Log in** or **Sign up** and choose **Continue with Google**. The first successful sign-in creates a library. Subsequent sign-ins use Google's stable account ID. If the email belongs to an existing password account, continue using its password. WebMind does not automatically merge accounts.

Without a client ID, WebMind hides the Google button and keeps email sign-in available.

### Email and password

Select **Sign in** at the bottom of the sidebar and choose **Create an account**. Enter a display name, email and password of at least 10 characters. Open your account menu to sign out. Sessions last up to 14 days.

By default, signed-in libraries use SQLite in `webmind-accounts.sqlite3`. Each account has its own chats, workspace names, saved URLs, titles, pins and ratings. Signed-out visitors on this local server see the shared, pre-existing `chat_logs/` workspace. Signing up starts a separate library. Use `WEBMIND_REQUIRE_LOGIN=1` to hide the shared workspace and require an account.

The browser reloads account data when it regains focus and every minute while visible and idle. The server keeps page indexes on its own disk and uses the same Gemini API key for all accounts.

### Optional PostgreSQL storage

Set `WEBMIND_DATABASE_URL` in the server’s .env to a PostgreSQL connection URL from a private database, then restart FastAPI. Use a database user with permission to create the three application tables. For example:

```dotenv
WEBMIND_DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require
```

PostgreSQL mode requires login. Switching databases selects a separate account store. Existing SQLite accounts and files stay on the original machine. Every client must reach the same API or a server configured with the same database. For HTTPS deployments set `WEBMIND_SECURE_COOKIES=1`. The default launch command listens only on the local machine.

## Try a comparison

1. Paste these URLs into **Website sources**, one per line, with **Deep crawl** turned off.

   ```text
   https://www.python.org/
   https://www.rust-lang.org/
   ```

2. Select **Load websites** and wait for **Ready to chat**.
3. Type *Which use cases and language features does each homepage emphasize?* and select **Compare websites**.
4. Click a citation in each column to check the evidence against the original page.

For a single-site walkthrough, enter one URL, enable **Deep crawl**, and choose the page and depth limits. The defaults are five pages and two link levels. Pages that require sign-in or JavaScript rendering may provide little readable text.

## Data and privacy

The server fetches the public URLs you submit. It sends page text to Google for embeddings and sends questions, relevant passages, and recent context to Gemini for answers. Use trusted public pages.

| Location | Contents |
| --- | --- |
| `chat_logs/` | Local conversations, cited excerpts, feedback, and chat settings |
| `.webmind/` | Persistent Chroma indexes and page metadata shared across chats |
| `.env` | Local API credentials and optional model settings |

Deleting a chat removes its saved conversation files. Shared website indexes are retained for reuse. A citation shows the excerpt saved with the answer, which may differ from the current live page.

## Development

| Path | Responsibility |
| --- | --- |
| [frontend/src/](frontend/src/) | React, TypeScript, chat controls, source management, and citation panels |
| [app.py](app.py) | FastAPI routes, streaming, cancellation, and serving the built frontend |
| [webmind/crawler.py](webmind/crawler.py) | Link discovery and HTML extraction |
| [webmind/research.py](webmind/research.py) | Indexing, retrieval, Gemini prompts, and citation validation |
| [webmind/comparison.py](webmind/comparison.py) | Per-page evidence and comparison tables |
| [webmind/chat_store.py](webmind/chat_store.py) | Conversation storage, titles, pinning, and deletion |
| [tests/](tests/) | Backend and API tests |

For live frontend development, keep FastAPI running and start Vite in a second terminal. Open the local URL printed by Vite.

```powershell
Set-Location frontend
npm.cmd run dev
```

Run the backend tests and rebuild the frontend from the project root.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
Push-Location frontend
npm.cmd run build
Pop-Location
```

## Answer languages

Use the language selector next to Send. **Auto** follows your question or a language you explicitly request. Select **English**, **हिन्दी** (Devanagari), or **Hinglish** (Roman script) to choose the response language independently of the question. Your browser remembers this setting. It applies to new answers, regenerations, comparisons, suggested follow-ups and new chat titles. Citations preserve the original website text.

## Research workspaces

Use the folder button in the sidebar to create a workspace. Existing conversations and their saved URLs start in **General**. The workspace selector filters Recents, search and saved websites. The browser remembers the last project you selected.

- Loading websites saves the indexed URLs in the active workspace. Choose **Saved sites**, select pages, then choose **Start chat** to reuse them.
- Choose **Move chat** from a conversation’s menu to move it and copy its source links to another workspace.
- Removing a saved link preserves the original conversation and citations. Removing a workspace moves its chats and saved links to General.

Workspaces organize local research. They share the underlying page index, and each chat retrieves evidence from its selected URLs. For the signed-out local workspace, membership and saved links live in `chat_logs/settings.json`.

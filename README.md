# WebMind AI

WebMind AI uses a React and TypeScript frontend and a local FastAPI server. Run commands from the project root in PowerShell with Python 3.12 and Node.js 22 installed. Put GOOGLE_API_KEY in the root .env file. Optional overrides are GEMINI_MODEL and EMBEDDING_MODEL.

## Initial setup

    python -m venv .venv
    .\.venv\Scripts\python.exe -m pip install -r requirement.txt
    Push-Location frontend
    npm.cmd ci
    npm.cmd run build
    Pop-Location

## Start the app

    .\.venv\Scripts\python.exe app.py

Open http://127.0.0.1:8000. FastAPI serves the compiled frontend and the API. For live frontend development, leave the API running and run npm.cmd run dev from frontend in another terminal. Open the URL printed by Vite. Rebuild after frontend edits to update the app on port 8000.

## Website chat

Load one trusted public URL per line or enable Deep crawl for one starting page. The server fetches submitted pages and sends content and questions to Gemini. Follow-ups use up to five exchanges. Click a numbered citation to read the saved passage and open its source.

Recents reads local conversations from chat_logs. Chroma indexes in .webmind are shared across conversations. Enable Refresh from websites to re-index pages. Deleting a chat removes its conversation files. Page indexes are stored separately.

## Verification

    .\.venv\Scripts\python.exe -m unittest discover -s tests
    Push-Location frontend
    npm.cmd run build
    Pop-Location


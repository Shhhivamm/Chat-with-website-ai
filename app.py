from crawler import crawl, CrawlError
import html
import streamlit.components.v1 as components
from chat_store import conversations, save_chat, update_chat, delete_chat
import asyncio
import os
from pathlib import Path
from uuid import uuid4
from urllib.parse import urlsplit

import streamlit as st
from dotenv import dotenv_values, load_dotenv

from research import ask, build_index, chat_model, parse_urls

st.set_page_config(page_title="WebMind AI", page_icon=":material/hub:", layout="centered")
# A Streamlit rerun shares the server's environment with previous runs.
env_path = Path(__file__).with_name(".env")
load_dotenv(env_path)  # Preserve optional model settings.
config = dotenv_values(env_path)
key = config.get("GOOGLE_API_KEY", os.getenv("GOOGLE_API_KEY"))
state = st.session_state
# LangChain's Gemini SDK constructs async gRPC clients even for sync calls.
# Streamlit runs each interaction in a worker thread without a default loop.
try:
    asyncio.get_running_loop()
except RuntimeError:
    if "sdk_loop" not in state or state.sdk_loop.is_closed():
        state.sdk_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(state.sdk_loop)
state.setdefault("urls", ())
state.setdefault("history", [])
state.setdefault("chat_id", uuid4().hex)




def toggle_theme():
    state.dark_theme = not state.get("dark_theme", False)
    state.animate_theme = True


dark = state.get("dark_theme", False)
st.button("Light theme" if dark else "Dark theme", key="theme_switch",
          icon=":material/light_mode:" if dark else ":material/dark_mode:", on_click=toggle_theme)
theme_file = "dark.css" if dark else "light.css"
styles = "\n".join(Path(__file__).with_name(name).read_text(encoding="utf-8-sig")
                   for name in ("style.css", theme_file))
st.markdown(f"<style>{styles}</style>", unsafe_allow_html=True)
if state.pop("animate_theme", False):
    previous_theme = "from-light" if dark else "from-dark"
    st.html(f'<div class="theme-reveal {previous_theme}" aria-hidden="true"></div>')


def select_example(url):
    state.page_input = url


def brand():
    st.markdown("""
    <div class="brand"><span class="symbol">✳</span> WebMind <span class="ai">AI</span></div>
    """, unsafe_allow_html=True)


def welcome():
    # A tilted wireframe globe with an orbit, drawn locally at any resolution.
    rings = "".join(f'<ellipse rx="{r}" ry="45"/>' for r in (10, 24, 36, 43))
    st.markdown(f"""
<div class="welcome">
<svg viewBox="0 0 210 132" width="198" aria-hidden="true">
<g transform="translate(105 66) rotate(24)" stroke="#8060ec" stroke-width="1.35" fill="none">
<circle r="45" fill="#aa90ff" fill-opacity=".12"/>{rings}
<ellipse rx="45" ry="12"/><ellipse rx="45" ry="29"/><ellipse rx="45" ry="40"/>
</g>
<g transform="translate(105 66) rotate(-22)" fill="#7754ea">
<ellipse rx="83" ry="16" fill="none" stroke="#9579fa" stroke-width="1.5"/>
<circle cx="-76" cy="6.5" r="4"/><circle cx="80" cy="-4" r="3"/>
</g>
<path fill="#855ff5" d="M157 8q1 12 12 13-11 1-12 13-1-12-12-13 11-1 12-13M47 35q1 7 7 8-6 1-7 8-1-7-7-8 6-1 7-8M163 87q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9"/>
</svg>
<h1>Chat with <span>your sources</span></h1>
<p>Add a link in the sidebar to ask questions, get summaries<br class="desktop"> and check answers against the original text.</p>
</div>""", unsafe_allow_html=True)


def reset_chat():
    state.history = []
    state.chat_id = uuid4().hex
    state.snapshot = False


def open_chat(chat):
    if state.urls != chat["urls"] and "index" in state:
        state.pop("index")
    state.urls = chat["urls"]
    state.page_input = "\n".join(state.urls)
    state.history = chat["history"]
    state.chat_id = chat["id"]
    state.snapshot = chat["legacy"]


@st.dialog("Rename chat")
def rename_dialog(chat, title):
    with st.form("rename_form_" + chat["id"], border=False):
        name = st.text_input("Chat name", value=title[:100], max_chars=100).strip()
        save, cancel = st.columns(2)
        if save.form_submit_button("Save", type="primary", use_container_width=True):
            if not name:
                st.error("Enter a chat name.")
            else:
                try:
                    update_chat(chat["id"], title=name)
                except OSError:
                    st.error("Could not save this name. Try again.")
                else:
                    st.rerun()
        if cancel.form_submit_button("Cancel", use_container_width=True):
            st.rerun()


@st.dialog("Delete chat?")
def delete_dialog(chat, title):
    st.text(title)
    st.write("This permanently deletes the conversation and its saved files.")
    cancel, confirm = st.columns(2)
    if cancel.button("Cancel", use_container_width=True):
        st.rerun()
    if confirm.button("Delete chat", type="primary", use_container_width=True):
        try:
            delete_chat(chat)
        except OSError:
            st.error("Could not finish deleting this chat. Try again.")
            return
        if chat["id"] == state.chat_id:
            reset_chat()
        st.rerun()


def chat_list():
    chats = conversations()
    if not chats:
        st.caption("Your conversations will appear here.")
        return
    search = st.text_input("Search chats", placeholder="Search chats", label_visibility="collapsed",
                           icon=":material/search:").strip().casefold()
    found = False
    for chat in chats:
        turns = chat["history"]
        if search and search not in (chat["title"] or "").casefold() and not any(search in t["question"].casefold() or search in t["answer"].casefold()
                              for t in turns):
            continue
        found = True
        title = " ".join(turns[0]["question"].split()) or "Untitled chat"
        if title.startswith("Summarize the main ideas") and chat["urls"]:
            title = "Summary · " + urlsplit(chat["urls"][0]).hostname
        title = chat["title"] or title
        ident = chat["id"]
        active = ident == state.chat_id
        item, menu = st.columns([5, 1], gap="small", vertical_alignment="center")
        item.button(title[:36] + ("…" if len(title) > 36 else ""), key="open_" + ident,
                    icon=":material/push_pin:" if chat["pinned"] else None,
                    type="primary" if active else "tertiary", on_click=open_chat,
                    args=(chat,), use_container_width=True, help=title)
        with menu.popover("Options", icon=":material/more_horiz:"):
            if st.button("Unpin" if chat["pinned"] else "Pin", key="pin_" + ident,
                         icon=":material/push_pin:", type="tertiary", use_container_width=True):
                update_chat(ident, pinned=not chat["pinned"])
                st.rerun()
            if st.button("Rename", key="rename_" + ident, icon=":material/edit:",
                         type="tertiary", use_container_width=True):
                state.pending_dialog = ("rename", chat, title)
            if st.button("Delete", key="delete_" + ident, icon=":material/delete:",
                         type="tertiary", use_container_width=True):
                state.pending_dialog = ("delete", chat, title)
    if not found:
        st.caption("No matching conversations.")


def persist():
    if state.get("snapshot"):
        state.chat_id = uuid4().hex
        state.snapshot = False
    try:
        save_chat(state.chat_id, state.urls, state.history)
    except OSError:
        state.save_warning = True


def rate(position, vote):
    turn = state.history[position]
    turn["feedback"] = None if turn.get("feedback") == vote else vote
    persist()


def copy_button(answer):
    components.html("""
    <style>body{margin:0}button{cursor:pointer;border:0;background:transparent;color:#8871df;
    font:600 14px system-ui;height:42px;padding:0 5px}button:hover{background:#9274ed20}</style>
    <button onclick="copyAnswer(this)">Copy</button>
    <textarea hidden>""" + html.escape(answer) + """</textarea>
    <script>
    async function copyAnswer(button) {
      const field = document.querySelector('textarea');
      try {
        await navigator.clipboard.writeText(field.value);
        button.innerText = 'Copied';
      } catch {
        field.hidden = false;
        field.select();
        button.innerText = document.execCommand('copy') ? 'Copied' : 'Failed';
        field.hidden = true;
      }
      setTimeout(() => button.innerText = 'Copy', 1600);
    }
    </script>""", height=44)


def show_turn(turn, position):
    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        st.markdown(turn["answer"])
        if turn["sources"]:
            with st.expander(f"View cited passages · {len(turn['sources'])}"):
                for i, source in enumerate(turn["sources"], 1):
                    st.link_button(f"[{i}] Open original page", source["url"], help=source["url"])
                    st.text(source["excerpt"])


        ident = f"{state.chat_id}_{position}"
        with st.container(key="controls_" + ident):
            copy, retry, up, down = st.columns([1, 2, 1, 1])
            with copy:
                copy_button(turn["answer"])
            retry.button("Regenerate", icon=":material/refresh:", key="retry_" + ident,
                         disabled=not state.urls, on_click=state.update, args=({"retry": position},))
            for column, vote, label in [(up, "up", "Helpful"), (down, "down", "Unhelpful")]:
                column.button(":material/thumb_" + vote + ":", key=vote + ident, help=label,
                              type="primary" if turn.get("feedback") == vote else "tertiary",
                              on_click=rate, args=(position, vote))


with st.sidebar:
    brand()
    st.markdown("#### Sources")
    st.caption("Paste one public page URL per line.")
    deep = st.toggle("Deep crawl", help="Follow internal links from one starting URL.")
    if deep:
        limit = st.slider("Maximum pages", 2, 20, 5)
        depth = st.slider("Link depth", 1, 4, 2)
        st.caption("Use one starting URL. Only links on the same origin are followed.")
    with st.form("pages"):
        raw = st.text_area("Website URLs", key="page_input", height=120, label_visibility="collapsed", placeholder="https://example.com/…",
                           help="Enter one public, text-based page per line.")
        load = st.form_submit_button("Load websites", icon=":material/add_link:", type="primary", use_container_width=True)
        refresh = st.checkbox("Refresh from websites", help="Download and re-index these pages when you click Load websites.")
    if not key:
        st.warning("Set GOOGLE_API_KEY in .env and reload the page.")
    if load and key:
        try:
            urls = parse_urls(raw)
            if not urls:
                raise ValueError()
        except ValueError:
            st.error("Enter one valid HTTP or HTTPS URL per line.")
        else:
            if deep and len(urls) != 1:
                st.error("Enter one URL for deep crawling.")
                st.stop()
            try:
                pages = None
                if deep:
                    with st.status("Discovering pages…") as status_box:
                        pages, skipped = crawl(urls[0], limit, depth,
                                               lambda message: status_box.update(label=message))
                        urls = tuple(pages)
                        status_box.update(label=f"Found {len(urls)} pages · {skipped} skipped")
                with st.spinner("Opening website indexes…"):
                    if pages or refresh:
                        index = build_index(urls, key, refresh=refresh, pages=pages)
                    else:
                        index = build_index(urls, key)
            except CrawlError as exc:
                st.error(str(exc))
            except Exception as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                cause = exc.__cause__ or exc
                code = getattr(cause, "code", None)
                if "API_KEY_INVALID" in str(cause) or code == 401:
                    st.error("Gemini rejected the API key. Update GOOGLE_API_KEY in .env and retry.")
                elif code == 429:
                    st.error("Gemini embedding quota or rate limit reached. Check your quota before retrying.")
                elif code == 403:
                    st.error("Gemini denied access. Check the API key restrictions and project permissions.")
                elif code == 404:
                    st.error("Gemini couldn't find the configured embedding model.")
                elif status:
                    st.error(f"Website request failed (HTTP {status}). Check the URL and page access.")
                else:
                    st.error(f"Indexing failed ({type(cause).__name__}). Check page access and Gemini settings.")
            else:
                state.index = index
                if urls != state.urls and state.urls:
                    reset_chat()
                state.urls = urls
    if state.urls:
        with st.expander(f"Active pages · {len(state.urls)}", expanded=len(state.urls) <= 2):
            for url in state.urls:
                st.link_button((urlsplit(url).hostname + urlsplit(url).path.rstrip("/"))[:35], url, help=url, use_container_width=True)
    st.button("New chat", icon=":material/edit_square:", on_click=reset_chat,
                  use_container_width=True)
    history_panel = st.expander("Recents", expanded=True)
    st.divider()
    with st.expander("About WebMind AI", icon=":material/info:"):
        st.caption("Gemini uses the last five exchanges for context. Pages and questions are sent to Google. Chats are saved locally. Change the theme in Settings.")
        st.caption("Deep crawl follows links on the same site. Sites requiring JavaScript or sign-in may be unavailable.")

count = len(state.urls)
status = f"{count} active source{'s' if count != 1 else ''}" if count else "No sources yet"
st.markdown(f'<div class="bar"><b>Research chat</b><span class="status {"live" if count else ""}">{status}</span></div>',
            unsafe_allow_html=True)
action = None
if not count and not state.history:
    welcome()
    st.markdown('<div class="label">Try a sample article</div>', unsafe_allow_html=True)
    examples = [("Subconscious", "psychology"), ("Solar System", "public"), ("Machine learning", "memory")]
    for col, (topic, icon) in zip(st.columns(3), examples):
        url = "https://en.wikipedia.org/wiki/" + topic.replace(" ", "_")
        col.button(topic, icon=f":material/{icon}:", on_click=select_example, args=(url,),
                   use_container_width=True, help="Fill the sidebar with this Wikipedia link")
    if state.get("page_input"):
        st.info("Select Load websites in the sidebar to start chatting.")
else:
    if not state.history:
        st.title("What would you like to know?", anchor=False)
        st.caption("Choose a starting point or ask your own question below.")
    prompts = [
        ("Summarize pages", "short_text", "Summarize the main ideas from the retrieved passages in simple terms."),
        ("Key concepts", "lightbulb", "Explain the key concepts in these sources in plain language."),
        ("Study questions", "quiz", "Write three study questions with short answers based on these sources."),
    ]
    if not count:
        st.info("This chat has no saved links. Load a website in the sidebar to continue.")
    elif "index" not in state:
        st.caption("Your next question will reuse saved indexes and load any missing pages.")
    for col, (label, icon, prompt) in zip(st.columns(3) if count else [], prompts):
        if col.button(label, key=icon, icon=f":material/{icon}:", use_container_width=True):
            action = prompt

retry = state.pop("retry", None)
if state.pop("save_warning", False):
    st.warning("Changes are available in this session but couldn't be saved locally.")
for position, turn in enumerate(state.history):
    with st.chat_message("user"):
        st.markdown(turn["question"])
    if retry == position:
        replacement = st.empty()
    else:
        show_turn(turn, position)

if state.history and count and retry is None:
    for i, question in enumerate(state.history[-1].get("questions", [])):
        if st.button(question, key=f"follow_{state.chat_id}_{len(state.history)}_{i}",
                     icon=":material/arrow_outward:", type="tertiary"):
            action = question

query = st.chat_input("Ask WebMind AI about your sources…" if count else "Load a website to start chatting",
                      disabled=not count)
query = state.history[retry]["question"] if retry is not None else action or query
if query and query.strip():
    if retry is None:
        with st.chat_message("user"):
            st.markdown(query)
        replacement = st.empty()
    try:
        with replacement.container(), st.chat_message("assistant", avatar=":material/auto_awesome:"):
            output = st.empty()
            output.caption("Finding supporting passages…")
            if "index" not in state:
                state.index = build_index(state.urls, key)
            result = ask(state.index, chat_model(key), state.history[:retry], query.strip(),
                         preview=output.markdown)
    except Exception:
        replacement.empty()
        if retry is not None:
            with replacement.container():
                show_turn(state.history[retry], retry)
        st.error("Couldn't generate a cited answer. Retry your question or check Gemini access and quota.")
    else:
        if retry is None:
            state.history.append(result)
        else:
            state.history[retry] = result
        persist()
        st.rerun()

with history_panel:
    chat_list()


pending = state.pop("pending_dialog", None)
if pending:
    action_name, selected_chat, selected_title = pending
    dialog = rename_dialog if action_name == "rename" else delete_dialog
    dialog(selected_chat, selected_title)

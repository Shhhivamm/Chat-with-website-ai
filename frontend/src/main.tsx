import { useState, useEffect, useRef } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import Markdown from "react-markdown";
import gfm from "remark-gfm";
import {
  ArrowUp,
  ArrowUpRight,
  Brain,
  Check,
  ChevronDown,
  Copy,
  Cpu,
  Ellipsis,
  ExternalLink,
  Globe2,
  Link2,
  Menu,
  Moon,
  PanelLeft,
  PenLine,
  Pin,
  PinOff,
  Plus,
  RefreshCw,
  Search,
  Sun,
  ThumbsDown,
  ThumbsUp,
  Trash2,
  X,
} from "lucide-react";
import {
  request,
  stream,
  title,
  type Chat,
  type Source,
  type Turn,
} from "./api";
import "./styles.css";

const mobile = () => matchMedia("(max-width:760px)").matches;
const tasks = [
  ["Summarize pages", "Summarize the main ideas of these pages."],
  ["Key concepts", "Explain the key concepts in plain language."],
  ["Study questions", "Write three study questions with short answers."],
];
function Globe() {
  return (
    <svg className="globe" viewBox="0 0 220 146" aria-hidden="true">
      <g
        transform="translate(110 73) rotate(24)"
        stroke="currentColor"
        strokeWidth="1.4"
        fill="none"
      >
        <circle r="51" fill="#a487ff20" />
        {[11, 26, 40, 48].map((r) => (
          <ellipse key={r} rx={r} ry="51" />
        ))}
        {[12, 29, 44].map((r) => (
          <ellipse key={r} rx="51" ry={r} />
        ))}
      </g>
      <g transform="translate(110 73) rotate(-22)" fill="currentColor">
        <ellipse
          rx="94"
          ry="19"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.6"
        />
        <circle cx="-88" cy="7" r="4" />
        <circle cx="89" cy="-6" r="3" />
      </g>
      <path
        fill="currentColor"
        d="M171 4q1 12 12 13-11 1-12 13-1-12-12-13 11-1 12-13M42 35q1 7 7 8-6 1-7 8-1-7-7-8 6-1 7-8M175 94q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9"
      />
    </svg>
  );
}
function Answer({ turn, open }: { turn: Turn; open: (i: number) => void }) {
  const text = turn.answer.replace(/\[(\d+)\](?!\()/g, (mark, n) =>
    turn.sources[Number(n) - 1] ? "[" + n + "](#cite-" + n + ")" : mark,
  );
  return (
    <Markdown
      remarkPlugins={[gfm]}
      components={{
        a: ({ href, children }) => {
          const i = Number(href?.match(/^#cite-(\d+)$/)?.[1]) - 1;
          return turn.sources[i] ? (
            <button className="cite" onClick={() => open(i)}>
              [{i + 1}]
            </button>
          ) : (
            <a href={href} target="_blank" rel="noreferrer">
              {children}
            </a>
          );
        },
      }}
    >
      {text}
    </Markdown>
  );
}

function App() {
  const [chats, setChats] = useState<Chat[]>([]);
  const [id, setId] = useState<string>();
  const chat = chats.find((c) => c.id === id);
  const turns = chat?.history || [];
  const [urls, setUrls] = useState<string[]>([]);
  const [raw, setRaw] = useState("");
  const [deep, setDeep] = useState(false),
    [refresh, setRefresh] = useState(false);
  const [limit, setLimit] = useState(5),
    [depth, setDepth] = useState(2);
  const [dark, setDark] = useState(localStorage.theme === "dark");
  const [sidebar, setSidebar] = useState(!mobile());
  const [menu, setMenu] = useState<string>();
  const [modal, setModal] = useState<{ chat: Chat; delete: boolean }>();
  const [source, setSource] = useState<Source & { number: number }>();
  const [search, setSearch] = useState(""),
    [input, setInput] = useState("");
  const [busy, setBusy] = useState(""),
    [error, setError] = useState(""),
    [notice, setNotice] = useState("");
  const [pending, setPending] = useState<{
    question: string;
    retry?: number;
  }>();
  const [copied, setCopied] = useState<number>();
  const bottom = useRef<HTMLDivElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);
  async function sync() {
    setChats(await (await request("chats")).json());
  }
  useEffect(() => {
    sync().catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (modal) dialog.current?.showModal();
  }, [modal]);
  useEffect(() => {
    function escape(e: KeyboardEvent) {
      if (e.key === "Escape") {
        setMenu(undefined);
        setSource(undefined);
        if (mobile()) setSidebar(false);
      }
    }
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, []);
  useEffect(() => {
    if (pending?.retry === undefined) bottom.current?.scrollIntoView();
  }, [pending, turns.length, id]);
  function toggleTheme(e: React.MouseEvent) {
    const r = e.currentTarget.getBoundingClientRect();
    const change = () => {
      localStorage.theme = dark ? "light" : "dark";
      flushSync(() => setDark(!dark));
    };
    if (
      !document.startViewTransition ||
      matchMedia("(prefers-reduced-motion:reduce)").matches
    )
      return change();
    document.documentElement.style.setProperty(
      "--origin",
      r.x + r.width / 2 + "px " + (r.y + r.height / 2) + "px",
    );
    document.startViewTransition(change);
  }
  function select(c?: Chat) {
    setId(c?.id);
    setInput("");
    setSource(undefined);
    setError("");
    setNotice("");
    setCopied(undefined);
    if (c) {
      setUrls(c.urls);
      setRaw(c.urls.join("\n"));
      setDeep(false);
    }
    if (mobile()) setSidebar(false);
  }
  async function modify(c: Chat, data?: object) {
    try {
      await request(
        "chats/" + encodeURIComponent(c.id),
        data ? "PATCH" : "DELETE",
        data,
      );
      if (!data && c.id === id) select();
      setModal(undefined);
      await sync();
    } catch (e) {
      setModal(undefined);
      setError(String(e));
    }
  }
  async function load() {
    setBusy("Opening indexes…");
    setError("");
    setNotice("");
    try {
      const result = await stream(
        "pages",
        { urls: raw.split("\n"), deep, depth, limit, refresh },
        setBusy,
      );
      if (urls.length && JSON.stringify(urls) !== JSON.stringify(result.urls))
        select();
      setUrls(result.urls!);
      setRefresh(false);
      setNotice(result.skipped ? result.skipped + " pages skipped" : "");
      if (mobile()) setSidebar(false);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy("");
    }
  }
  async function ask(question: string, retry?: number) {
    question = question.trim();
    if (!question || busy || !urls.length) return;
    if (retry === undefined) setInput("");
    setSource(undefined);
    setBusy("Finding supporting passages…");
    setError("");
    setPending({ question, retry });
    try {
      const result = await stream(
        "ask",
        { urls, ident: id, question, retry },
        setBusy,
      );
      await sync();
      setId(result.ident);
    } catch (e) {
      setError(String(e));
      if (retry === undefined) setInput(question);
    } finally {
      setPending(undefined);
      setBusy("");
    }
  }
  const list = chats.filter((c) =>
    [title(c), ...c.history.flatMap((t) => [t.question, t.answer])]
      .join(" ")
      .toLowerCase()
      .includes(search.toLowerCase()),
  );
  const displayed: Turn[] =
    pending && pending.retry === undefined
      ? [...turns, { question: pending.question, answer: "", sources: [] }]
      : turns;
  return (
    <div
      className={"app " + (dark ? "dark " : "") + (sidebar ? "expanded" : "")}
      onClick={() => setMenu(undefined)}
    >
      {sidebar && (
        <>
          <div className="shade" onClick={() => setSidebar(false)} />
          <aside>
            <div className="brand">
              <span>✳</span>WebMind <b>AI</b>
              <button
                aria-label="Collapse sidebar"
                onClick={() => setSidebar(false)}
              >
                <PanelLeft />
              </button>
            </div>
            <fieldset disabled={!!busy}>
              <h3>Sources</h3>
              <p>
                {deep
                  ? "Enter one starting URL."
                  : "Paste one public page URL per line."}
              </p>
              <textarea
                aria-label="Website URLs"
                value={raw}
                placeholder="https://example.com/…"
                onChange={(e) => setRaw(e.target.value)}
              />
              <label>
                <input
                  type="checkbox"
                  checked={deep}
                  onChange={(e) => setDeep(e.target.checked)}
                />
                Deep crawl
              </label>
              {deep && (
                <>
                  {[
                    ["Pages", limit, 2, 20],
                    ["Depth", depth, 1, 4],
                  ].map(([name, v, min, max], i) => (
                    <label key={name}>
                      {name}
                      <input
                        type="range"
                        min={min}
                        max={max}
                        value={v}
                        onChange={(e) =>
                          (i ? setDepth : setLimit)(+e.target.value)
                        }
                      />
                      {v}
                    </label>
                  ))}
                </>
              )}
              <label>
                <input
                  type="checkbox"
                  checked={refresh}
                  onChange={(e) => setRefresh(e.target.checked)}
                />
                Refresh from websites
              </label>
              <button
                className="primary wide"
                disabled={!raw.trim()}
                onClick={load}
              >
                <Link2 />
                Load websites
              </button>
              {busy && !pending && <p role="status">{busy}</p>}
              {notice && <p>{notice}</p>}
              {!!urls.length && (
                <details>
                  <summary>Active pages · {urls.length}</summary>
                  {urls.map((url) => (
                    <a key={url} href={url} target="_blank" rel="noreferrer">
                      {url}
                    </a>
                  ))}
                </details>
              )}
              <button className="wide outline" onClick={() => select()}>
                <Plus />
                New chat
              </button>
              <details open>
                <summary>
                  Recents <ChevronDown />
                </summary>
                <div className="search">
                  <Search />
                  <input
                    type="search"
                    placeholder="Search chats"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                  />
                </div>
                {!list.length && (
                  <p>
                    {search ? "No matches" : "Your chats will appear here."}
                  </p>
                )}
                {list.map((c) => (
                  <div
                    key={c.id}
                    className={
                      "row " +
                      (id === c.id ? "active " : "") +
                      (menu === c.id ? "opened" : "")
                    }
                  >
                    <button title={title(c)} onClick={() => select(c)}>
                      {c.pinned && <Pin />}
                      <span>{title(c)}</span>
                    </button>
                    <button
                      className="dots"
                      aria-label={"Options for " + title(c)}
                      onClick={(e) => {
                        e.stopPropagation();
                        setMenu(menu === c.id ? undefined : c.id);
                      }}
                    >
                      <Ellipsis />
                    </button>
                    {menu === c.id && (
                      <div className="actions">
                        <button
                          onClick={() => modify(c, { pinned: !c.pinned })}
                        >
                          {c.pinned ? <PinOff /> : <Pin />}
                          {c.pinned ? "Unpin" : "Pin"}
                        </button>
                        <button
                          onClick={() => setModal({ chat: c, delete: false })}
                        >
                          <PenLine />
                          Rename
                        </button>
                        <button
                          className="danger"
                          onClick={() => setModal({ chat: c, delete: true })}
                        >
                          <Trash2 />
                          Delete
                        </button>
                      </div>
                    )}
                  </div>
                ))}
              </details>
            </fieldset>
            <details>
              <summary>About WebMind AI</summary>
              <p>
                Gemini uses the last five exchanges for context. Pages and
                questions go to Google. Chats and indexes are saved locally.
              </p>
            </details>
          </aside>
        </>
      )}
      <main>
        <header>
          {!sidebar && (
            <button aria-label="Open sidebar" onClick={() => setSidebar(true)}>
              <Menu />
            </button>
          )}
          <strong>Research chat</strong>
          <small>
            {urls.length
              ? urls.length + " active source" + (urls.length === 1 ? "" : "s")
              : "No sources yet"}
          </small>
          <button
            title={dark ? "Light theme" : "Dark theme"}
            aria-label="Switch theme"
            onClick={toggleTheme}
          >
            {dark ? <Sun /> : <Moon />}
          </button>
        </header>
        <section>
          {!urls.length && !turns.length && (
            <div className="welcome">
              <Globe />
              <h1>
                Chat with <b>your sources</b>
              </h1>
              <p>
                Add a link in the sidebar to ask questions, get summaries
                <br /> and check answers against the original text.
              </p>
              <h4>Try a sample article</h4>
              <div className="options">
                {["Subconscious", "Solar System", "Machine learning"].map(
                  (name, i) => {
                    const Icon = [Brain, Globe2, Cpu][i];
                    return (
                      <button
                        key={name}
                        disabled={!!busy}
                        onClick={() => {
                          setSidebar(true);
                          setRaw(
                            "https://en.wikipedia.org/wiki/" +
                              name.replace(" ", "_"),
                          );
                        }}
                      >
                        <Icon />
                        {name}
                      </button>
                    );
                  },
                )}
              </div>
            </div>
          )}
          {!!urls.length && (
            <>
              {!displayed.length && <h2>What would you like to know?</h2>}
              <div className="options">
                {tasks.map(([label, q]) => (
                  <button disabled={!!busy} key={label} onClick={() => ask(q)}>
                    {label}
                  </button>
                ))}
              </div>
            </>
          )}
          {displayed.map((turn, i) => {
            const waiting = pending && (pending.retry ?? turns.length) === i;
            return (
              <article key={i}>
                <div className="user">{turn.question}</div>
                {waiting ? (
                  <Markdown>{busy}</Markdown>
                ) : (
                  <>
                    <Answer
                      turn={turn}
                      open={(n) =>
                        setSource({ ...turn.sources[n], number: n + 1 })
                      }
                    />
                    <div className="tools">
                      <button
                        title="Copy"
                        onClick={async () => {
                          try {
                            await navigator.clipboard.writeText(turn.answer);
                            setCopied(i);
                            setTimeout(() => setCopied(undefined), 1600);
                          } catch {
                            setError("Clipboard access denied.");
                          }
                        }}
                      >
                        {copied === i ? <Check /> : <Copy />}
                      </button>
                      <button
                        title="Regenerate"
                        disabled={!urls.length || !!busy}
                        onClick={() => ask(turn.question, i)}
                      >
                        <RefreshCw />
                      </button>
                      {["up", "down"].map((v) => (
                        <button
                          key={v}
                          title={v === "up" ? "Helpful" : "Unhelpful"}
                          disabled={!!busy}
                          aria-pressed={turn.feedback === v}
                          onClick={() =>
                            chat &&
                            modify(chat, {
                              position: i,
                              feedback: turn.feedback === v ? null : v,
                            })
                          }
                        >
                          {v === "up" ? <ThumbsUp /> : <ThumbsDown />}
                        </button>
                      ))}
                    </div>
                    {i === turns.length - 1 &&
                      !busy &&
                      turn.questions?.map((q) => (
                        <button
                          key={q}
                          className="follow"
                          onClick={() => ask(q)}
                        >
                          <ArrowUpRight />
                          {q}
                        </button>
                      ))}
                  </>
                )}
              </article>
            );
          })}
          <div ref={bottom} />
        </section>
        <footer>
          {error && (
            <div role="alert">
              {error}
              <button onClick={() => setError("")}>
                <X />
              </button>
            </div>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              ask(input);
            }}
          >
            <textarea
              rows={1}
              disabled={!urls.length || !!busy}
              value={input}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  ask(input);
                }
              }}
              onChange={(e) => setInput(e.target.value)}
              placeholder={
                urls.length
                  ? "Ask WebMind AI about your sources…"
                  : "Load a website to start chatting"
              }
            />
            <button
              className="primary"
              aria-label="Send"
              disabled={!input.trim() || !!busy}
            >
              <ArrowUp />
            </button>
          </form>
        </footer>
      </main>
      {source && (
        <div className="drawer">
          <button
            aria-label="Close source"
            onClick={() => setSource(undefined)}
          >
            <X />
          </button>
          <b>Source [{source.number}]</b>
          <h2>{source.title || new URL(source.url).hostname}</h2>
          <small>{new URL(source.url).hostname}</small>
          <blockquote>{source.excerpt}</blockquote>
          <a href={source.url} target="_blank" rel="noreferrer">
            Open original page <ExternalLink />
          </a>
        </div>
      )}
      {modal && (
        <dialog ref={dialog} onCancel={() => setModal(undefined)}>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const name = String(
                new FormData(e.currentTarget).get("title") || "",
              ).trim();
              if (modal.delete || name)
                modify(modal.chat, modal.delete ? undefined : { title: name });
            }}
          >
            <h2>{modal.delete ? "Delete chat?" : "Rename chat"}</h2>
            {modal.delete ? (
              <p>
                Permanently delete “{title(modal.chat)}” and its saved chat
                files?
              </p>
            ) : (
              <input
                name="title"
                aria-label="Chat name"
                required
                maxLength={100}
                defaultValue={title(modal.chat).slice(0, 100)}
              />
            )}
            <button type="button" onClick={() => setModal(undefined)}>
              Cancel
            </button>
            <button className="primary">
              {modal.delete ? "Delete chat" : "Save"}
            </button>
          </form>
        </dialog>
      )}
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);

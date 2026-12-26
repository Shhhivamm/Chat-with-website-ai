import { Home } from "./Home";
import { AccountGate, type Profile } from "./Account";
import {
  ProjectDialog,
  ProjectPicker,
  type Project,
  type ProjectAction,
} from "./Projects";
import { Download, FolderInput } from "lucide-react";
import { ExportDialog } from "./ExportDialog";
import { ChatContainer, ChatMessage } from "./Conversation";
import "@fontsource-variable/geist";
import {
  Sidebar,
  ChatHeader,
  WelcomeScreen,
  SourceManager,
  ToastNotification,
} from "./Workspace";
import { useState, useEffect, useRef } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";

import {
  ArrowUp,
  Languages,
  GitCompareArrows,
  Square,
  Check,
  ChevronDown,
  Ellipsis,
  ExternalLink,
  Link2,
  PenLine,
  Pin,
  PinOff,
  Search,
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
function friendlyError(e: unknown) {
  const msg = e instanceof Error ? e.message : String(e);
  if (/Failed to fetch|ConnectionError|Timeout/.test(msg))
    return "Connection failed. Check the server and website address.";
  if (/HTTPError|ValueError|Empty website/.test(msg))
    return "Could not extract readable content. Try a public text-based page.";
  return msg;
}
function ChatHistory({
  list,
  search,
  setSearch,
  menu,
  setMenu,
  id,
  select,
  modify,
  setModal,
  move,
  onExport,
}: {
  list: Chat[];
  search: string;
  setSearch: (s: string) => void;
  menu?: string;
  setMenu: (s?: string) => void;
  id?: string;
  select: (c: Chat) => void;
  modify: (c: Chat, d: object) => void;
  move: (c: Chat) => void;
  onExport: (c: Chat) => void;
  setModal: (m: { chat: Chat; delete: boolean }) => void;
}) {
  const today = new Date();
  const calendar = (d: Date) =>
    Date.UTC(d.getFullYear(), d.getMonth(), d.getDate());
  const groups: Record<string, Chat[]> = {};
  for (const c of list) {
    const age = (calendar(today) - calendar(new Date(c.date))) / 86400000;
    const group = c.pinned
      ? "Pinned"
      : age === 0
        ? "Today"
        : age === 1
          ? "Yesterday"
          : age <= 7
            ? "Previous 7 Days"
            : "Older";
    (groups[group] ??= []).push(c);
  }
  return (
    <details open className="history">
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
        <p>{search ? "No matches" : "Your chats will appear here."}</p>
      )}
      {Object.entries(groups).map(([group, items]) => (
        <div key={group}>
          <h5>{group}</h5>
          {items.map((c) => (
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
                  <button onClick={() => modify(c, { pinned: !c.pinned })}>
                    {c.pinned ? <PinOff /> : <Pin />}
                    {c.pinned ? "Unpin" : "Pin"}
                  </button>
                  <button onClick={() => move(c)}>
                    <FolderInput />
                    Move chat
                  </button>
                  <button onClick={() => onExport(c)}>
                    <Download />
                    Export
                  </button>
                  <button onClick={() => setModal({ chat: c, delete: false })}>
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
        </div>
      ))}
    </details>
  );
}

function ChatComposer({
  language,
  setLanguage,
  urls,
  input,
  setInput,
  busy,
  stop,
  stopping,
  ask,
  showSources,
}: {
  urls: string[];
  language: string;
  setLanguage: (v: string) => void;
  input: string;
  setInput: (s: string) => void;
  busy: string;
  stop?: () => void;
  stopping: boolean;
  ask: (s: string) => void;
  showSources: () => void;
}) {
  const area = useRef<HTMLTextAreaElement>(null);
  useEffect(() => {
    if (area.current) {
      area.current.style.height = "auto";
      area.current.style.height = area.current.scrollHeight + "px";
    }
  }, [input]);
  const send = () => {
    if (!urls.length) showSources();
    else ask(input);
  };
  return (
    <footer>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <textarea
          ref={area}
          rows={1}
          aria-label="Ask WebMind AI"
          disabled={!!busy}
          value={input}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              send();
            }
          }}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask WebMind AI about your sources…"
        />
        <div>
          <button type="button" onClick={showSources}>
            <Link2 />
            {urls.length ? urls.length + " attached" : "Add sources"}
          </button>
          <label className="language" title="Answer language">
            <Languages aria-hidden="true" />
            <select
              aria-label="Answer language"
              value={language}
              disabled={!!busy}
              onChange={(e) => setLanguage(e.target.value)}
            >
              <option value="auto">Auto</option>
              <option value="en">English</option>
              <option value="hi">हिन्दी</option>
              <option value="hinglish">Hinglish</option>
            </select>
          </label>
          {stop ? (
            <button
              type="button"
              className="primary stop"
              aria-label="Stop generation"
              title="Stop generation"
              disabled={stopping}
              onClick={stop}
            >
              <Square size={16} fill="currentColor" />
            </button>
          ) : (
            <button
              className="primary"
              aria-label="Send"
              disabled={!input.trim() || !!busy || !urls.length}
            >
              <ArrowUp />
            </button>
          )}
        </div>
      </form>
      <small>
        AI-generated responses may contain inaccuracies. Always verify important
        information with original sources.
      </small>
    </footer>
  );
}
function App({ profile }: { profile: Profile }) {
  const projectKey = profile.user
    ? "webmind.project." + profile.user.id
    : "webmind.project";
  const [language, setLanguage] = useState(
    () => localStorage.getItem("webmind.language") || "auto",
  );
  useEffect(() => {
    localStorage.setItem("webmind.language", language);
  }, [language]);
  const [projects, setProjects] = useState<Project[]>([]);
  const [projectId, setProjectId] = useState(
    () => localStorage.getItem(projectKey) || "general",
  );
  const [projectAction, setProjectAction] = useState<ProjectAction>();
  const current = projects.find((p) => p.id === projectId) || projects[0];
  const workspace = current?.id || "general";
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
  const [dark, setDark] = useState(localStorage.theme !== "light");
  const [sidebar, setSidebar] = useState(!mobile());
  const [compact, setCompact] = useState(mobile);
  useEffect(() => {
    const media = matchMedia("(max-width:760px)");
    function resize() {
      setCompact(media.matches);
      setSidebar(!media.matches);
    }
    media.addEventListener("change", resize);
    return () => media.removeEventListener("change", resize);
  }, []);
  const [menu, setMenu] = useState<string>();
  const [exportChat, setExportChat] = useState<Chat>();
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
  async function syncProjects() {
    setProjects(await (await request("workspaces")).json());
  }
  function switchProject(next: string) {
    select();
    setProjectId(next);
    localStorage.setItem(projectKey, next);
    setSearch("");
    setUrls([]);
    setRaw("");
    setDeep(false);
    setRefresh(false);
    setMenu(undefined);
    setSidebar(true);
  }
  async function sync() {
    await syncProjects();
    const saved: Chat[] = await (await request("chats")).json();
    setChats(saved);
    return saved;
  }
  useEffect(() => {
    const resume = location.hash.split("/")[1];
    sync()
      .then((saved) => {
        const chat = saved.find((c) => c.id === resume);
        if (chat) {
          switchProject(chat.workspace);
          select(chat);
        }
      })
      .catch((e) => setError(e.message));
  }, []);
  useEffect(() => {
    if (!profile.user || busy || modal || projectAction) return;
    function refresh() {
      if (document.visibilityState === "visible")
        sync().catch((e) => setError(friendlyError(e)));
    }
    window.addEventListener("focus", refresh);
    const timer = setInterval(refresh, 60000);
    return () => {
      window.removeEventListener("focus", refresh);
      clearInterval(timer);
    };
  }, [profile.user, busy, modal, projectAction]);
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
    if ((turns.length || pending) && pending?.retry === undefined)
      bottom.current?.scrollIntoView();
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
      setError(friendlyError(e));
    }
  }
  function showSources() {
    setSidebar(true);
    requestAnimationFrame(() => document.getElementById("urls")?.focus());
  }
  function remove(url: string) {
    const next = urls.filter((u) => u !== url);
    if (chat) select();
    setUrls(next);
    setRaw(next.join("\n"));
    setDeep(false);
    setNotice("Source detached from this chat");
  }
  async function load() {
    const entries = raw
      .split("\n")
      .map((u) => u.trim())
      .filter(Boolean);
    if (deep && entries.length !== 1)
      return setError("Deep crawl needs one starting URL.");
    if (entries.some((u) => !URL.canParse(u) || !/^https?:\/\//i.test(u)))
      return setError("Enter a full http:// or https:// URL on each line.");

    setBusy("Connecting…");
    setError("");
    setNotice("");
    try {
      const result = await stream(
        "pages",
        { workspace, urls: raw.split("\n"), deep, depth, limit, refresh },
        (status) =>
          setBusy(
            status.startsWith("Opening ")
              ? "Preparing knowledge base…"
              : status,
          ),
      );
      if (urls.length && JSON.stringify(urls) !== JSON.stringify(result.urls))
        select();
      setUrls(result.urls!);
      await syncProjects();
      setRefresh(false);
      setNotice(
        (result.notice || "Ready to chat") +
          (result.skipped ? " · " + result.skipped + " pages skipped" : ""),
      );
      if (mobile()) setSidebar(false);
    } catch (e) {
      setError(friendlyError(e));
    } finally {
      setBusy("");
    }
  }
  const generation = useRef<string | undefined>(undefined);
  const stopRequested = useRef(false);
  const [stopping, setStopping] = useState(false);
  function stop() {
    stopRequested.current = true;
    setStopping(true);
    const current = generation.current;
    if (current)
      request("generations/" + current + "/stop", "POST").catch(() => {
        if (generation.current === current) {
          stopRequested.current = false;
          setStopping(false);
          setError("Unable to stop generation. Please try again.");
        }
      });
  }
  async function ask(question: string, retry?: number, compare = false) {
    question = question.trim();
    if (!question || busy || !urls.length) return;
    if (retry === undefined) setInput("");
    setSource(undefined);
    setNotice("");
    setBusy("Finding supporting passages…");
    setError("");
    setPending({ question, retry });
    try {
      const result = await stream(
        "ask",
        {
          urls,
          workspace,
          ident: id,
          question,
          retry,
          language,
          comparison:
            urls.length > 1 &&
            (compare || /^(compare|contrast)\b/i.test(question)),
        },
        setBusy,
        (current) => {
          generation.current = current;
          if (stopRequested.current) stop();
        },
      );
      if (result.notice) setNotice(result.notice);
      if (result.stopped) {
        if (retry === undefined) setInput(question);
        setNotice("Generation stopped");
        return;
      }
      await sync();
      setId(result.ident);
    } catch (e) {
      setError(friendlyError(e));
      if (retry === undefined) setInput(question);
    } finally {
      generation.current = undefined;
      stopRequested.current = false;
      setStopping(false);
      setPending(undefined);
      setBusy("");
    }
  }
  const list = chats
    .filter((c) => c.workspace === workspace)
    .filter((c) =>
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
      {sidebar && <div className="shade" onClick={() => setSidebar(false)} />}
      <Sidebar
        profile={profile}
        visible={sidebar}
        close={() => setSidebar(false)}
        dark={dark}
        toggle={toggleTheme}
        newChat={() => {
          select();
          setUrls([]);
          setRaw("");
          setDeep(false);
        }}
        busy={!!busy || !current}
      >
        {current && (
          <ProjectPicker
            current={current}
            projects={projects}
            choose={switchProject}
            open={setProjectAction}
          />
        )}
        <SourceManager
          {...{
            raw,
            setRaw,
            deep,
            setDeep,
            refresh,
            setRefresh,
            limit,
            setLimit,
            depth,
            setDepth,
            urls,
            remove,
            load,
          }}
          processing={pending ? "" : busy}
          titles={
            new Map(
              turns.flatMap((t) =>
                t.sources.map((s) => [s.url, s.title || ""] as const),
              ),
            )
          }
        />
        <ChatHistory
          {...{
            list,
            search,
            setSearch,
            menu,
            setMenu,
            select,
            modify,
            setModal,
            move: setProjectAction,
            onExport: setExportChat,
            id,
          }}
        />
      </Sidebar>
      <main inert={compact && sidebar}>
        <ChatHeader
          onExport={chat ? () => setExportChat(chat) : undefined}
          sidebar={sidebar}
          show={showSources}
          count={urls.length}
          name={chat && title(chat)}
        />
        <ChatContainer>
          {!urls.length && !turns.length && (
            <WelcomeScreen
              disabled={!!busy}
              start={(links, prompt) => {
                setRaw(links.join("\n"));
                setInput(prompt);
                setDeep(false);
                showSources();
                setNotice("Sample added. Select Load websites to begin.");
              }}
            />
          )}
          {!urls.length && !!turns.length && (
            <button className="outline" onClick={showSources}>
              Add a source to continue this chat
            </button>
          )}
          {!!urls.length && (
            <>
              {!displayed.length && <h2>What would you like to know?</h2>}
              <div className={"options " + (urls.length > 1 ? "multiple" : "")}>
                {urls.length > 1 && (
                  <button
                    className="compare"
                    title="Compare all loaded pages using your draft question or a general overview"
                    disabled={!!busy}
                    onClick={() =>
                      ask(
                        input.trim() ||
                          "Compare the key points, similarities and differences across these pages.",
                        undefined,
                        true,
                      )
                    }
                  >
                    <GitCompareArrows />
                    Compare websites
                  </button>
                )}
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
              <ChatMessage
                key={i}
                {...{
                  turn,
                  i,
                  waiting: !!waiting,
                  busy,
                  ask,
                  setSource,
                  setError,
                  copied,
                  setCopied,
                }}
                last={i === turns.length - 1}
                hasSources={!!urls.length}
                rate={(data) => chat && modify(chat, data)}
              />
            );
          })}
          <div ref={bottom} />
        </ChatContainer>
        <ChatComposer
          language={language}
          setLanguage={setLanguage}
          stop={pending ? stop : undefined}
          stopping={stopping}
          {...{ urls, input, setInput, busy, ask, showSources }}
        />
      </main>
      {(error || notice) && (
        <ToastNotification
          message={error || notice}
          error={!!error}
          close={() => {
            setNotice("");
            setError("");
          }}
        />
      )}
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
      {projectAction && current && (
        <ProjectDialog
          action={projectAction}
          current={current}
          projects={projects}
          active={urls}
          close={() => setProjectAction(undefined)}
          done={async (next) => {
            await sync();
            if (projectAction === "sources") return;
            if (next) switchProject(next);
            if (typeof projectAction === "object") select(projectAction);
            setProjectAction(undefined);
          }}
          useSites={(sites) => {
            select();
            setUrls(sites);
            setRaw(sites.join("\n"));
            setDeep(false);
            setRefresh(false);
            setProjectAction(undefined);
          }}
        />
      )}
      {exportChat && (
        <ExportDialog
          chat={exportChat}
          close={() => setExportChat(undefined)}
        />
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
function Site({ profile }: { profile: Profile }) {
  const [route, setRoute] = useState(location.hash);
  useEffect(() => {
    const change = () => setRoute(location.hash);
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  if (
    route.split("/")[0] === "#workspace" &&
    (profile.user || !profile.required)
  )
    return <App key={route} profile={profile} />;
  return <Home profile={profile} />;
}
createRoot(document.getElementById("root")!).render(
  <AccountGate>{(profile) => <Site profile={profile} />}</AccountGate>,
);

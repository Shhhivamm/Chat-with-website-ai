import { flushSync } from "react-dom";
import { AccountMenu, type Profile } from "./Account";
import { Download } from "lucide-react";
import { useEffect, useState } from "react";
import {
  Orbit,
  Compass,
  FileText,
  Globe2,
  GitCompareArrows,
  ArrowUpRight,
  Link2,
  LoaderCircle,
  CheckCircle2,
  X,
  SlidersHorizontal,
  ChevronDown,
  Plus,
  PanelLeft,
  Moon,
  Sun,
  Settings2,
  House,
  Menu,
  AlertCircle,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export function BrandLogo({ small = false }: { small?: boolean }) {
  return (
    <span className={"logo " + (small ? "small" : "")}>
      <Orbit />
    </span>
  );
}

function KnowledgeGlobe() {
  const nodes = [
    [112, 78],
    [148, 51],
    [201, 66],
    [230, 102],
    [179, 133],
    [133, 113],
    [175, 88],
    [211, 118],
  ];
  return (
    <svg className="globe" viewBox="0 0 340 182" aria-hidden="true">
      <defs>
        <radialGradient id="sphere" cx=".33" cy=".25" r=".8">
          <stop stopColor="#b293ff" stopOpacity=".32" />
          <stop offset="1" stopColor="#724bf4" stopOpacity=".06" />
        </radialGradient>
        <linearGradient id="orbit">
          <stop stopColor="#8262f9" stopOpacity=".25" />
          <stop offset=".5" stopColor="#ac91ff" />
          <stop offset="1" stopColor="#7354f8" stopOpacity=".5" />
        </linearGradient>
      </defs>
      <g fill="currentColor">
        {Array.from({ length: 48 }, (_, i) => (
          <circle
            key={i}
            cx={18 + ((i * 71) % 302)}
            cy={18 + ((i * i * 47) % 148)}
            r={i % 5 === 0 ? 1.5 : 0.75}
            opacity={0.22 + (i % 6) * 0.1}
          />
        ))}
      </g>
      <g
        fill="none"
        stroke="currentColor"
        strokeWidth=".8"
        transform="translate(170 91) rotate(23)"
      >
        <circle r="73" fill="url(#sphere)" />
        {Array.from({ length: 10 }, (_, i) => (
          <ellipse
            key={i}
            rx={73 * Math.sin(((i + 1) * Math.PI) / 21)}
            ry="73"
            opacity=".49"
          />
        ))}
        {Array.from({ length: 13 }, (_, i) => {
          const y = (i - 6) * 10.9;
          const x = Math.sqrt(73 ** 2 - y ** 2);
          return <ellipse key={i} cy={y} rx={x} ry={x * 0.145} opacity=".45" />;
        })}
      </g>
      <g stroke="url(#orbit)" fill="none">
        <ellipse
          cx="170"
          cy="91"
          rx="137"
          ry="30"
          transform="rotate(-21 170 91)"
          strokeWidth="1.5"
        />
        <ellipse
          cx="170"
          cy="91"
          rx="128"
          ry="44"
          transform="rotate(24 170 91)"
        />
        <path
          d="M50 140L112 78 148 51 201 66 230 102 211 118 179 133 133 113 112 78 175 88 201 66 291 42M148 51L175 88 179 133M133 113L175 88 230 102"
          opacity=".8"
        />
      </g>
      {[...nodes, [50, 140], [291, 42], [69, 37], [267, 148]].map(
        ([x, y], i) => (
          <g key={i}>
            <circle cx={x} cy={y} r="7" opacity=".2" fill="currentColor" />
            <circle cx={x} cy={y} r="3" fill="#bca6ff" stroke="#fff" />
          </g>
        ),
      )}
    </svg>
  );
}

const cards: [LucideIcon, string, string, string[], string][] = [
  [
    Compass,
    "Explore a topic",
    "Understand complex subjects.",
    ["Subconscious"],
    "Explain the central ideas in simple terms.",
  ],
  [
    FileText,
    "Summarize an article",
    "Extract key insights instantly.",
    ["Solar System"],
    "Summarize the article in five key points.",
  ],
  [
    Globe2,
    "Research a website",
    "Ask questions about web content.",
    ["Machine learning"],
    "What are the main concepts and applications?",
  ],
  [
    GitCompareArrows,
    "Compare information",
    "Find connections across sources.",
    ["Machine learning", "Artificial intelligence"],
    "Compare the two topics using a table.",
  ],
];
function QuickActionCard({
  card,
  start,
  disabled,
}: {
  card: (typeof cards)[number];
  start: (urls: string[], q: string) => void;
  disabled: boolean;
}) {
  const [Icon, label, description, topics, q] = card;
  return (
    <button
      className="quick"
      disabled={disabled}
      title={"Use Wikipedia sample: " + topics.join(", ")}
      onClick={() =>
        start(
          topics.map(
            (t) => "https://en.wikipedia.org/wiki/" + t.replaceAll(" ", "_"),
          ),
          q,
        )
      }
    >
      <span>
        <Icon />
      </span>
      <ArrowUpRight />
      <strong>{label}</strong>
      <small>{description}</small>
    </button>
  );
}
export function WelcomeScreen({
  start,
  disabled,
}: {
  start: (urls: string[], q: string) => void;
  disabled: boolean;
}) {
  return (
    <div className="welcome">
      <KnowledgeGlobe />
      <h1>
        Explore the web. <b>Understand more.</b>
      </h1>
      <p>
        Turn any website into an intelligent conversation. Explore ideas,
        uncover insights, and get answers grounded in your sources.
      </p>
      <div className="cards">
        {cards.map((c) => (
          <QuickActionCard
            key={c[1]}
            card={c}
            start={start}
            disabled={disabled}
          />
        ))}
      </div>
    </div>
  );
}

function SourceCard({
  url,
  remove,
  title,
}: {
  url: string;
  remove: () => void;
  title?: string;
}) {
  const [failed, setFailed] = useState(false);
  const page = new URL(url);
  return (
    <div className="source">
      {failed ? (
        <Globe2 />
      ) : (
        <img
          src={page.origin + "/favicon.ico"}
          referrerPolicy="no-referrer"
          alt=""
          onError={() => setFailed(true)}
        />
      )}
      <a href={url} target="_blank" rel="noreferrer" title={url}>
        {title || page.hostname}
        <small>{title ? page.hostname : page.pathname}</small>
      </a>
      <CheckCircle2 className="success" aria-label="Ready" />
      <button aria-label={"Remove " + url} onClick={remove}>
        <X />
      </button>
    </div>
  );
}
type Controls = {
  raw: string;
  setRaw: (v: string) => void;
  deep: boolean;
  setDeep: (v: boolean) => void;
  refresh: boolean;
  setRefresh: (v: boolean) => void;
  limit: number;
  setLimit: (v: number) => void;
  depth: number;
  setDepth: (v: number) => void;
  urls: string[];
  remove: (v: string) => void;
  load: () => void;
  processing: string;
  titles: Map<string, string>;
};
export function SourceManager(p: Controls) {
  return (
    <div className="sources">
      <h3>Website sources</h3>
      <div className="urlbox">
        <Link2 />
        <textarea
          id="urls"
          aria-label="Website URLs"
          value={p.raw}
          rows={2}
          placeholder="Paste website URLs…"
          onChange={(e) => p.setRaw(e.target.value)}
        />
      </div>
      <small>{p.deep ? "One starting URL" : "One URL per line"}</small>
      <label>
        Deep crawl
        <input
          type="checkbox"
          role="switch"
          checked={p.deep}
          onChange={(e) => p.setDeep(e.target.checked)}
        />
      </label>
      {p.deep && (
        <>
          <label>
            Pages{" "}
            <input
              type="range"
              min={2}
              max={20}
              value={p.limit}
              onChange={(e) => p.setLimit(+e.target.value)}
            />
            {p.limit}
          </label>
          <label>
            Depth
            <input
              type="range"
              min={1}
              max={4}
              value={p.depth}
              onChange={(e) => p.setDepth(+e.target.value)}
            />
            {p.depth}
          </label>
        </>
      )}
      <details>
        <summary>
          <SlidersHorizontal />
          Advanced settings
          <ChevronDown />
        </summary>
        <label>
          Force re-index
          <input
            type="checkbox"
            role="switch"
            checked={p.refresh}
            onChange={(e) => p.setRefresh(e.target.checked)}
          />
        </label>
      </details>
      <button
        className="wide outline"
        disabled={!p.raw.trim()}
        onClick={p.load}
      >
        {p.processing ? (
          <LoadingIndicator text={p.processing} />
        ) : (
          <>
            <Plus />
            Load websites
          </>
        )}
      </button>
      {p.processing && <div className="skeleton" />}
      {!!p.urls.length && (
        <details open={p.urls.length <= 3}>
          <summary className="success">
            Ready to chat · {p.urls.length}{" "}
            {p.urls.length === 1 ? "page" : "pages"}
            <ChevronDown />
          </summary>
          {p.urls.map((url) => (
            <SourceCard
              key={url}
              url={url}
              title={p.titles.get(url)}
              remove={() => p.remove(url)}
            />
          ))}
        </details>
      )}
    </div>
  );
}
export function LoadingIndicator({ text }: { text: string }) {
  return (
    <span className="loading" role="status">
      <LoaderCircle />
      {text}
    </span>
  );
}
export function useTheme() {
  const [dark, setDark] = useState(localStorage.theme !== "light");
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
  return { dark, toggleTheme };
}
export function ThemeToggle({
  dark,
  toggle,
}: {
  dark: boolean;
  toggle: React.MouseEventHandler;
}) {
  return (
    <button
      className="squashSwitch"
      role="switch"
      aria-checked={dark}
      aria-label="Dark mode"
      title={dark ? "Use light theme" : "Use dark theme"}
      onClick={toggle}
    >
      <span>{dark ? <Moon /> : <Sun />}</span>
    </button>
  );
}
export function Sidebar({
  profile,
  children,
  visible,
  close,
  newChat,
  busy,
}: {
  children: React.ReactNode;
  visible: boolean;
  close: () => void;
  profile: Profile;
  newChat: () => void;
  busy: boolean;
}) {
  const [settings, setSettings] = useState(false);
  return (
    <aside inert={!visible}>
      <div className="rail">
        <div className="brand">
          <BrandLogo />
          WebMind <b>AI</b>
          <button aria-label="Collapse sidebar" onClick={close}>
            <PanelLeft />
          </button>
        </div>
        <button className="primary wide" disabled={busy} onClick={newChat}>
          <Plus />
          New chat
        </button>
        <fieldset disabled={busy}>{children}</fieldset>
        {settings && (
          <div className="settings">
            <strong>Workspace settings</strong>
            <p>
              Gemini uses the last five exchanges. Pages and questions go to
              Google. Page indexes are stored on the server.
            </p>
            <button
              onClick={() => {
                setSettings(false);
                document.getElementById("urls")?.focus();
              }}
            >
              Manage sources
            </button>
          </div>
        )}
        <AccountMenu profile={profile} busy={busy} />
        <div className="railfoot">
          <button
            aria-label="Settings"
            aria-expanded={settings}
            onClick={() => setSettings(!settings)}
          >
            <Settings2 /> Settings
          </button>
        </div>
      </div>
    </aside>
  );
}
export function ChatHeader({
  signup,
  dark,
  toggle,
  onExport,
  sidebar,
  show,
  count,
  name,
}: {
  sidebar: boolean;
  show: () => void;
  count: number;
  name?: string;
  dark: boolean;
  toggle: React.MouseEventHandler;
  onExport?: () => void;
  signup: React.ReactNode;
}) {
  return (
    <header>
      {!sidebar && (
        <button aria-label="Open sidebar" onClick={show}>
          <Menu />
        </button>
      )}
      <a
        href="#home"
        style={{ display: "flex", color: "inherit" }}
        aria-label="Home and analytics"
        title="Home and analytics"
      >
        <House />
      </a>
      <strong>{name || "Research chat"}</strong>
      <small className={count ? "ready" : ""}>
        {count
          ? count + " source" + (count === 1 ? "" : "s")
          : "No sources yet"}
      </small>
      {onExport && (
        <button
          className="export"
          aria-label="Export conversation"
          title="Export conversation"
          onClick={onExport}
        >
          <Download />
          <span>Export</span>
        </button>
      )}
      {signup}
      <ThemeToggle dark={dark} toggle={toggle} />
    </header>
  );
}
export function ToastNotification({
  message,
  error,
  close,
}: {
  message: string;
  error: boolean;
  close: () => void;
}) {
  useEffect(() => {
    if (!error) {
      const timer = setTimeout(close, 3600);
      return () => clearTimeout(timer);
    }
  }, [message, error]);
  return (
    <div className="toast" role={error ? "alert" : "status"}>
      {error ? <AlertCircle /> : <CheckCircle2 />}
      {message}
      <button aria-label="Dismiss" onClick={close}>
        <X />
      </button>
    </div>
  );
}

import { useState, useEffect, useRef } from "react";
import {
  ArrowRight,
  Globe2,
  Quote,
  Columns2,
  Languages,
  FolderOpen,
  Download,
  Sparkles,
  ChartNoAxesColumn,
  Link2,
  MessageCircle,
  CirclePlay,
} from "lucide-react";
import {
  sessionChanged,
  AccountForm,
  AccountMenu,
  DemoSignup,
  type Profile,
} from "./Account";
import { BrandLogo, ThemeToggle, useTheme } from "./Workspace";
import { request, title, type Chat } from "./api";
import type { Project } from "./Projects";
import "./home.css";

function Planet() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = ref.current!;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    const reduce = matchMedia("(prefers-reduced-motion: reduce)");
    let frame = 0;
    function draw(ms: number) {
      const c = ctx!;
      const t = reduce.matches ? 0 : ms * 0.00012;
      c.setTransform(2, 0, 0, 2, 600, 510);
      c.clearRect(-300, -255, 600, 510);
      c.rotate(0.31);
      // Project a rippling spherical mesh, fading the far hemisphere.
      for (let i = 1; i < 92; i++) {
        const a = (i * Math.PI) / 92;
        const n = Math.round(176 * Math.sin(a));
        for (let j = 0; j < n; j++) {
          const b = (j * 2 * Math.PI) / n + t;
          const r =
            171 +
            7 * Math.sin(6 * b + 5 * a + t * 3) * Math.sin(a) +
            4 * Math.sin(a * 13 + t);
          const z = Math.sin(a) * Math.cos(b);
          const x = r * Math.sin(a) * Math.sin(b),
            y = r * Math.cos(a);
          c.globalAlpha =
            z < 0 ? 0.13 : 0.55 + 0.42 * Math.cos(a * 6 + b * 3 + t);
          c.fillStyle = i % 5 === 0 ? "#fff" : x > 40 ? "#bdaaff" : "#9274ff";
          const d = 1.5 + Math.max(0, z);
          c.fillRect(x, y, d, d);
        }
      }
      c.rotate(-0.7);
      for (const [k, r] of [235, 281].entries()) {
        c.globalAlpha = 0.63;
        c.strokeStyle = "#b19aff";
        c.lineWidth = k ? 0.6 : 1.3;
        c.beginPath();
        c.ellipse(0, 0, r, 65 + k * 26, 0, -0.8, Math.PI + 0.8);
        c.stroke();
        const angle = (t * (k ? 1.5 : 2) + k * 3.3) % (Math.PI * 2);
        c.globalAlpha = 1;
        c.shadowColor = "#b491ff";
        c.shadowBlur = 24;
        c.fillStyle = "white";
        c.beginPath();
        c.arc(
          r * Math.cos(angle),
          (65 + k * 26) * Math.sin(angle),
          4,
          0,
          Math.PI * 2,
        );
        c.fill();
        c.shadowBlur = 0;
      }
      if (!reduce.matches) frame = requestAnimationFrame(draw);
    }
    const observer = new IntersectionObserver(([entry]) => {
      cancelAnimationFrame(frame);
      if (entry.isIntersecting) draw(performance.now());
    });
    observer.observe(canvas);
    return () => {
      observer.disconnect();
      cancelAnimationFrame(frame);
    };
  }, []);
  return (
    <div className="planet" aria-hidden="true">
      <canvas width="1200" height="1020" ref={ref} />
      <i>
        <Link2 />
      </i>
      <i>
        <Quote />
      </i>
      <i>
        <MessageCircle />
      </i>
    </div>
  );
}

const features = [
  [
    Globe2,
    "Explore a whole site",
    "Start with one URL. Follow links across the site and refresh your index as pages change.",
  ],
  [
    Quote,
    "Trace every citation",
    "Open a citation beside the answer to read the original passage and visit its page.",
  ],
  [
    Columns2,
    "Compare websites",
    "Line up claims in a side-by-side table and see which source supports each one.",
  ],
  [
    Languages,
    "Ask in your language",
    "Switch between English, Hindi and Hinglish as you explore a topic.",
  ],
  [
    FolderOpen,
    "Keep projects separate",
    "Group chats and sources by workspace. Pin the conversations you return to most.",
  ],
  [
    Download,
    "Take your findings with you",
    "Export a conversation with its citations as PDF, Markdown or plain text.",
  ],
] as const;

function Dashboard({ name }: { name: string }) {
  const [data, setData] = useState<[Chat[], Project[]]>();
  const [failed, setFailed] = useState(false);
  const [filter, setFilter] = useState("");
  useEffect(() => {
    Promise.all(
      ["chats", "workspaces"].map(async (path) => (await request(path)).json()),
    )
      .then(([chats, projects]) => setData([chats, projects]))
      .catch(() => setFailed(true));
  }, []);
  if (!data)
    return (
      <div id="analytics">
        {failed ? (
          <button onClick={() => location.reload()}>
            Couldn’t load analytics. Retry
          </button>
        ) : (
          "Loading analytics…"
        )}
      </div>
    );
  const chats = data[0]
    .filter((c) => !filter || c.workspace === filter)
    .sort((a, b) => b.date.localeCompare(a.date));
  const projects = data[1].filter((p) => !filter || p.id === filter);
  const turns = chats.flatMap((c) => c.history);
  const pages = new Set([...projects, ...chats].flatMap((item) => item.urls));
  const domains = new Map<string, number>();
  for (const turn of turns)
    for (const source of turn.sources || []) {
      try {
        const host = new URL(source.url).hostname;
        domains.set(host, (domains.get(host) || 0) + 1);
      } catch {
        continue;
      }
    }
  const ranked = [...domains].sort((a, b) => b[1] - a[1]).slice(0, 5);
  return (
    <div id="analytics">
      <div className="homeRow">
        <div>
          <b className="kicker">
            <ChartNoAxesColumn /> Personal analytics
          </b>
          <h2>Welcome back, {name}</h2>
        </div>
        <select
          aria-label="Filter by workspace"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="">All workspaces</option>
          {data[1].map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>
      <div className="metrics">
        {[
          ["Saved chats", chats.length],
          ["Questions", turns.length],
          ["Saved URLs", pages.size],
          ["Comparisons", turns.filter((t) => t.comparison).length],
        ].map(([label, value]) => (
          <div key={label}>
            {label}
            <strong>{value}</strong>
          </div>
        ))}
      </div>
      <div className="homePanels">
        <div>
          <h3>Sources in answers</h3>
          {ranked.length
            ? ranked.map(([host, count]) => (
                <div key={host}>
                  {host} <b style={{ float: "right" }}>{count}</b>
                  <div
                    className="meter"
                    style={{ width: (100 * count) / ranked[0][1] + "%" }}
                  />
                </div>
              ))
            : "Sources will appear here as you research."}
        </div>
        <div>
          <h3>Recent chats</h3>
          {chats.length
            ? chats.slice(0, 5).map((c) => (
                <a key={c.id} href={"#workspace/" + c.id}>
                  <span>{title(c)}</span>
                  <ArrowRight />
                </a>
              ))
            : "Start a chat to see it here."}
        </div>
      </div>
      <a className="homePrimary" href="#workspace">
        Open workspace <ArrowRight />
      </a>
    </div>
  );
}

export function Home({ profile }: { profile: Profile }) {
  const { dark, toggleTheme } = useTheme();
  const dialog = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<"login" | "register">();
  function open(register = false) {
    setMode(register ? "register" : "login");
    dialog.current?.showModal();
  }
  const { user } = profile;
  const [starting, setStarting] = useState(false);
  const [demoError, setDemoError] = useState("");
  async function startDemo() {
    setStarting(true);
    setDemoError("");
    try {
      await request("account/demo", "POST", {});
      window.history.replaceState(null, "", "/");
      sessionChanged();
    } catch (error) {
      setStarting(false);
      setDemoError(
        error instanceof Error ? error.message : "Unable to start demo.",
      );
    }
  }
  const go = (id: string) =>
    document.getElementById(id)?.scrollIntoView({
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "instant"
        : "smooth",
    });
  return (
    <div className={dark ? "app dark landing" : "app landing"}>
      <div className="homeWrap">
        <div className="homeNav homeRow">
          <div>
            <BrandLogo />
            WebMind <em>AI</em>
          </div>
          <button onClick={() => go("features")}>Features</button>
          {user ? (
            <>
              <button onClick={() => go("analytics")}>Analytics</button>
              <AccountMenu profile={profile} busy={false} />
            </>
          ) : (
            <>
              <button onClick={() => open()}>Log in</button>
              <button className="homePrimary" onClick={() => open(true)}>
                Sign up <ArrowRight />
              </button>
            </>
          )}
          <ThemeToggle dark={dark} toggle={toggleTheme} />
        </div>
        {user?.demo && (
          <div className="demoIntro">
            <BrandLogo />
            <div>
              <b>Live demo · 1 hour</b>
              <br />
              Open your workspace to ask about Mars and Venus or load your own
              public pages. Sign up before the demo ends to keep your research.
            </div>
            <DemoSignup profile={profile} />
          </div>
        )}
        {user && <Dashboard name={user.name} />}
        <div className="homeHero">
          <div>
            <b className="kicker">
              <Sparkles /> AI-powered web research
            </b>
            <h1>
              Ask the web.
              <br />
              <span>See the proof.</span>
            </h1>
            <p>
              Turn websites into conversations. Compare sources, ask follow-up
              questions and jump straight to the passages behind each answer.
            </p>
            <div className="homeActions">
              {user ? (
                <a className="homePrimary" href="#workspace">
                  Open workspace <ArrowRight />
                </a>
              ) : (
                <>
                  <button className="homePrimary" onClick={() => open(true)}>
                    Get started <ArrowRight />
                  </button>
                </>
              )}
              {!user && profile.demoEnabled && (
                <button
                  className="tryDemo"
                  disabled={starting}
                  onClick={startDemo}
                >
                  <CirclePlay /> {starting ? "Starting…" : "Try Demo"}
                </button>
              )}
            </div>
            {demoError && <p role="alert">{demoError}</p>}
            {!user && !profile.required && (
              <a className="localWorkspace" href="#workspace">
                Open local workspace <ArrowRight />
              </a>
            )}
          </div>
          <Planet />
        </div>
        <div id="features">
          <b className="kicker">Features</b>
          <h2>From first link to final answer.</h2>
          <div className="featureGrid">
            {features.map(([Icon, label, copy]) => (
              <div key={label}>
                <Icon />
                <h3>{label}</h3>
                {copy}
              </div>
            ))}
          </div>
        </div>
        <dialog
          ref={dialog}
          className="accountDialog"
          onClose={() => setMode(undefined)}
        >
          {mode && (
            <AccountForm
              profile={profile}
              initialRegister={mode === "register"}
              close={() => dialog.current?.close()}
            />
          )}
        </dialog>
      </div>
    </div>
  );
}

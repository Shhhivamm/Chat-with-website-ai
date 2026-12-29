import Markdown from "react-markdown";
import gfm from "remark-gfm";
import {
  ChevronDown,
  ExternalLink,
  X,
  ArrowUpRight,
  Copy,
  Check,
  RefreshCw,
  ThumbsUp,
  ThumbsDown,
} from "lucide-react";
import { BrandLogo, LoadingIndicator } from "./Workspace";
import type { Turn, Source } from "./api";

export function ChatContainer({ children }: { children: React.ReactNode }) {
  return <section aria-label="Conversation">{children}</section>;
}
function CitationChip({ number, open }: { number: number; open: () => void }) {
  return (
    <button className="cite" onClick={open} aria-label={"Source " + number}>
      [{number}]
    </button>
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
            <CitationChip number={i + 1} open={() => open(i)} />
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

type MessageProps = {
  turn: Turn;
  i: number;
  waiting: boolean;
  busy: string;
  last: boolean;
  hasSources: boolean;
  guided?: boolean;
  ask: (q: string, retry?: number) => void;
  rate: (data: { position: number; feedback: string | null }) => void;
  setSource: (source: Source & { number: number }) => void;
  setError: (error: string) => void;
  copied?: number;
  setCopied: (i?: number) => void;
};
export function ChatMessage({
  turn,
  i,
  waiting,
  busy,
  last,
  hasSources,
  guided,
  ask,
  rate,
  setSource,
  setError,
  copied,
  setCopied,
}: MessageProps) {
  return (
    <article className={turn.comparison ? "comparison" : undefined}>
      <div className="user">{turn.question}</div>
      <div className="assistant">
        <BrandLogo small />
        <div className="answer">
          {waiting && busy === "Finding supporting passages…" ? (
            <LoadingIndicator text={busy} />
          ) : waiting ? (
            <Markdown>{busy}</Markdown>
          ) : (
            <>
              <Answer
                turn={turn}
                open={(n) => setSource({ ...turn.sources[n], number: n + 1 })}
              />
              {turn.sources.length > 0 && (
                <details className="previews">
                  <summary>
                    Sources · {turn.sources.length}
                    <ChevronDown />
                  </summary>
                  {turn.sources.map((ref, n) => (
                    <button
                      key={n}
                      onClick={() => setSource({ ...ref, number: n + 1 })}
                    >
                      [{n + 1}] {ref.title || new URL(ref.url).hostname}
                      <small>{ref.excerpt}</small>
                    </button>
                  ))}
                </details>
              )}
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
                {!guided && (
                  <button
                    title="Regenerate"
                    disabled={!hasSources || !!busy}
                    onClick={() => ask(turn.question, i)}
                  >
                    <RefreshCw />
                  </button>
                )}
                {["up", "down"].map((v) => (
                  <button
                    key={v}
                    title={v === "up" ? "Helpful" : "Unhelpful"}
                    disabled={!!busy}
                    aria-pressed={turn.feedback === v}
                    onClick={() =>
                      rate({
                        position: i,
                        feedback: turn.feedback === v ? null : v,
                      })
                    }
                  >
                    {v === "up" ? <ThumbsUp /> : <ThumbsDown />}
                  </button>
                ))}
              </div>
              {last &&
                !busy &&
                turn.questions?.map((q) => (
                  <button key={q} className="follow" onClick={() => ask(q)}>
                    <ArrowUpRight />
                    {q}
                  </button>
                ))}
            </>
          )}
        </div>
      </div>
    </article>
  );
}

export function SourceDrawer({
  source,
  close,
}: {
  source: Source & { number: number };
  close: () => void;
}) {
  return (
    <div className="drawer">
      <button aria-label="Close source" onClick={close}>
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
  );
}

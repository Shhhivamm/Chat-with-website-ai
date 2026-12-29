import { useState, useEffect, useRef } from "react";
import { ArrowLeft, RotateCcw } from "lucide-react";
import { ChatContainer, ChatMessage, SourceDrawer } from "./Conversation";
import { ThemeToggle, useTheme, BrandLogo } from "./Workspace";
import type { Turn, Source } from "./api";

const mars = {
  title: "Mars Facts · NASA",
  url: "https://science.nasa.gov/mars/facts/",
  excerpt: "As Mars orbits the Sun, it completes one rotation every 24.6 hours",
};
const venus = {
  title: "Venus Facts · NASA",
  url: "https://science.nasa.gov/venus/facts/",
  excerpt:
    "243 Earth days long — longer even than a Venus year (one trip around the Sun), which takes only 225 Earth days.",
};
const year = {
  ...mars,
  excerpt:
    "A year on Mars lasts 668.6 sols, which is the same as 687 Earth days.",
};
const examples: Turn[] = [
  {
    question: "Compare Mars and Venus using NASA’s fact sheets.",
    comparison: true,
    sources: [mars, venus, year],
    answer: `**Venus takes longer to spin once than to orbit the Sun.** Mars spins at nearly Earth’s pace but has a much longer year.

| Measurement | Mars | Venus |
| --- | --- | --- |
| One rotation | 24.6 hours [1] | 243 Earth days [2] |
| One orbit | 687 Earth days [3] | 225 Earth days [2] |`,
  },
  {
    question: "Why is a rotation longer than a year on Venus?",
    sources: [venus],
    answer:
      "A rotation measures a planet spinning on its axis. A year measures its trip around the Sun. Venus finishes that trip in 225 Earth days, **18 days before** it completes one full spin. [1]",
  },
  {
    question: "How many Earth years is a year on Mars?",
    sources: [year],
    answer:
      "Mars takes 687 Earth days to orbit the Sun. [1] Divide by 365.25 and you get **about 1.88 Earth years**.",
  },
  {
    question: "Explain the difference in Hinglish",
    sources: [mars, venus],
    answer:
      "Mars apni axis par ek rotation **24.6 hours** mein complete karta hai. [1] Venus ko ek rotation ke liye **243 Earth days** lagte hain, lekin Sun ka ek chakkar sirf 225 Earth days mein poora ho jaata hai. [2]",
  },
];

export function Demo() {
  const { dark, toggleTheme } = useTheme();
  const [history, setHistory] = useState([examples[0]]);
  const [source, setSource] = useState<Source & { number: number }>();
  const [copied, setCopied] = useState<number>();
  const [error, setError] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const next = examples.filter(
    (example) => !history.some((turn) => turn.question === example.question),
  );
  useEffect(() => {
    if (history.length > 1) bottom.current?.scrollIntoView({ block: "end" });
  }, [history.length]);
  return (
    <div className={dark ? "app dark" : "app"}>
      <main>
        <header>
          <a className="demoExit" href="#home">
            <ArrowLeft /> Exit demo
          </a>
          <strong>Guided demo</strong>
          <button
            title="Restart demo"
            aria-label="Restart demo"
            onClick={() => {
              setHistory([examples[0]]);
              setSource(undefined);
              setCopied(undefined);
              setError("");
            }}
          >
            <RotateCcw />
          </button>
          <ThemeToggle dark={dark} toggle={toggleTheme} />
        </header>
        <ChatContainer>
          <div className="demoIntro">
            <BrandLogo />
            <div>
              <b>Explore two NASA pages</b>
              <br />
              Open a numbered citation or choose a follow-up below. These sample
              answers are prewritten. Nothing is saved.
            </div>
          </div>
          {history.map((turn, i) => (
            <ChatMessage
              key={turn.question}
              guided
              turn={{ ...turn, questions: next.map((item) => item.question) }}
              i={i}
              last={i === history.length - 1}
              waiting={false}
              busy=""
              hasSources
              ask={(q) => {
                const item = next.find((t) => t.question === q);
                if (item) {
                  setSource(undefined);
                  setHistory([...history, item]);
                }
              }}
              rate={({ feedback }) =>
                setHistory(
                  history.map((t, j) =>
                    j === i ? { ...t, feedback: feedback ?? undefined } : t,
                  ),
                )
              }
              {...{ setSource, copied, setCopied, setError }}
            />
          ))}
          {error && <p role="alert">{error}</p>}
          {!next.length && (
            <a className="demoExit" href="#home">
              Return to WebMind AI
            </a>
          )}
          <div ref={bottom} />
        </ChatContainer>
      </main>
      {source && (
        <SourceDrawer source={source} close={() => setSource(undefined)} />
      )}
    </div>
  );
}

export type Source = { title?: string; url: string; excerpt: string };
export type Turn = {
  comparison?: boolean;
  question: string;
  answer: string;
  sources: Source[];
  questions?: string[];
  feedback?: string;
};
export type Chat = {
  workspace: string;
  date: string;
  id: string;
  title?: string;
  pinned: boolean;
  history: Turn[];
  urls: string[];
};
export const title = (c: Chat) => c.title || c.history[0].question;
type Message = {
  error?: string;
  stopped?: boolean;
  status?: string;
  preview?: string;
  urls?: string[];
  ident?: string;
  skipped?: number;
  notice?: string;
};
let identity = "";
export function setIdentity(id: string) {
  identity = id;
}

export async function request(path: string, method = "GET", data?: unknown) {
  const r = await fetch("/api/" + path, {
    method,
    headers: { "Content-Type": "application/json", "X-WebMind-User": identity },
    body: JSON.stringify(data),
  });
  if (r.status === 401 && !path.startsWith("account")) location.reload();
  if (!r.ok) {
    const e = await r.json().catch(() => ({}));
    throw Error(typeof e.detail === "string" ? e.detail : "Request failed");
  }
  return r;
}
export async function stream(
  path: string,
  data: unknown,
  receive: (text: string) => void,
  onStart?: (id: string) => void,
) {
  const r = await request(path, "POST", data);
  const generation = r.headers.get("X-Generation-ID");
  if (generation) onStart?.(generation);
  const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let notice = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) throw Error("Connection interrupted. Reload and retry.");
    buffer += value;
    const lines = buffer.split("\n");
    buffer = lines.pop()!;
    for (const line of lines) {
      const msg: Message = JSON.parse(line);
      if (msg.error) throw Error(msg.error);
      if (msg.notice) {
        notice = msg.notice;
        continue;
      }
      if (msg.stopped || msg.ident || msg.urls) return { ...msg, notice };
      receive(msg.preview || msg.status || "");
    }
  }
}

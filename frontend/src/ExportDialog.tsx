import { useEffect, useRef, useState } from "react";
import { FileText, FileCode, File, X } from "lucide-react";
import { type Chat, request, title } from "./api";

export function ExportDialog({
  chat,
  close,
}: {
  chat: Chat;
  close: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  async function save(format: string) {
    setBusy(true);
    setError("");
    try {
      const response = await request(
        "chats/" + encodeURIComponent(chat.id) + "/export/" + format,
      );
      const file = await response.blob();
      const link = document.createElement("a");
      link.href = URL.createObjectURL(file);
      link.download = decodeURIComponent(
        response.headers.get("Content-Disposition")?.split("UTF-8''")[1] ||
          "WebMind AI." + format,
      );
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 30000);
      close();
    } catch (e) {
      setError(
        e instanceof Error ? e.message : "Download failed. Please retry.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <dialog
      ref={dialog}
      className="exportDialog"
      aria-label="Export conversation"
      onCancel={close}
    >
      <button aria-label="Close" onClick={close}>
        <X />
      </button>
      <h2>Export conversation</h2>
      <p>{title(chat)}</p>
      <small>Includes saved answers, citations and source passages.</small>
      <fieldset disabled={busy}>
        <button onClick={() => save("pdf")}>
          <FileText />
          PDF <small>.pdf</small>
        </button>
        <button onClick={() => save("md")}>
          <FileCode />
          Markdown <small>.md</small>
        </button>
        <button onClick={() => save("txt")}>
          <File />
          Plain text <small>.txt</small>
        </button>
      </fieldset>
      {busy && <p role="status">Preparing download…</p>}
      {error && <p role="alert">{error}</p>}
    </dialog>
  );
}

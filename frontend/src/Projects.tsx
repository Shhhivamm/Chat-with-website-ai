import { useEffect, useRef, useState } from "react";
import {
  FolderOpen,
  FolderPlus,
  PenLine,
  Trash2,
  X,
  Library,
} from "lucide-react";
import { request, title, type Chat } from "./api";

export type Project = { id: string; name: string; urls: string[] };
export type ProjectAction = "create" | "rename" | "delete" | "sources" | Chat;

export function ProjectPicker({
  projects,
  current,
  choose,
  open,
}: {
  projects: Project[];
  current: Project;
  choose: (id: string) => void;
  open: (intent: ProjectAction) => void;
}) {
  return (
    <div className="projectPicker">
      <div className="projectName">
        <FolderOpen />
        <select
          aria-label="Research workspace"
          value={current.id}
          onChange={(e) => choose(e.target.value)}
        >
          {projects.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
        <button
          aria-label="Create workspace"
          title="Create workspace"
          onClick={() => open("create")}
        >
          <FolderPlus />
        </button>
      </div>
      <div className="projectTools">
        <button onClick={() => open("sources")}>
          <Library />
          Saved sites · {current.urls.length}
        </button>
        <button
          aria-label="Rename workspace"
          title="Rename workspace"
          onClick={() => open("rename")}
        >
          <PenLine />
        </button>
        {current.id !== "general" && (
          <button
            aria-label="Remove workspace"
            title="Remove workspace"
            onClick={() => open("delete")}
          >
            <Trash2 />
          </button>
        )}
      </div>
    </div>
  );
}

type Props = {
  action: ProjectAction;
  projects: Project[];
  current: Project;
  close: () => void;
  done: (project?: string) => Promise<void>;
  useSites: (urls: string[]) => void;
  active: string[];
};
export function ProjectDialog({
  action,
  projects,
  current,
  close,
  done,
  useSites,
  active,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [waiting, setWaiting] = useState(false);
  const [sites, setSites] = useState(current.urls);
  const [checked, setChecked] = useState(
    current.urls.filter((u) => active.includes(u)),
  );
  const moving = typeof action === "object";
  const heading = moving
    ? "Move chat"
    : {
        create: "Create workspace",
        rename: "Rename workspace",
        delete: "Remove workspace?",
        sources: "Saved websites",
      }[action];
  const path = "workspaces/" + current.id;
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  async function execute(task: () => Promise<void>) {
    setWaiting(true);
    setError("");
    try {
      await task();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to save changes.");
    } finally {
      setWaiting(false);
    }
  }
  async function submit(form: FormData) {
    const name = String(form.get("name") || "").trim();
    if (moving) {
      const destination = String(form.get("destination"));
      await request("chats/" + encodeURIComponent(action.id), "PATCH", {
        workspace: destination,
      });
      await done(destination);
    } else if (action === "create") {
      const result = await request("workspaces", "POST", { name });
      await done((await result.json()).id);
    } else if (action === "rename") {
      await request(path, "PATCH", { name });
      await done();
    } else if (action === "delete") {
      await request(path, "DELETE");
      await done("general");
    } else useSites(checked);
  }
  return (
    <dialog
      className="projectDialog"
      ref={dialog}
      aria-label={heading}
      onCancel={close}
    >
      <h2>{heading}</h2>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          execute(() => submit(form));
        }}
      >
        <fieldset disabled={waiting}>
          {moving ? (
            <>
              <p>{title(action)}</p>
              <label>
                Destination
                <select name="destination" required>
                  {projects
                    .filter((p) => p.id !== current.id)
                    .map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))}
                </select>
              </label>
              {projects.length === 1 && <p>Create another workspace first.</p>}
            </>
          ) : action === "sources" ? (
            <>
              <p>
                {sites.length
                  ? "Choose pages for a new chat. Removing a link here keeps earlier citations intact."
                  : "Load a website to save it in this workspace."}
              </p>
              {sites.map((url) => (
                <div key={url} className="savedSite">
                  <label>
                    <input
                      type="checkbox"
                      checked={checked.includes(url)}
                      onChange={(e) =>
                        setChecked(
                          e.target.checked
                            ? [...checked, url]
                            : checked.filter((u) => u !== url),
                        )
                      }
                    />
                    {url}
                  </label>
                  <button
                    type="button"
                    title="Remove from saved sites"
                    aria-label={"Forget " + url}
                    onClick={() =>
                      execute(async () => {
                        await request(path + "/sources", "DELETE", { url });
                        setSites(sites.filter((u) => u !== url));
                        setChecked(checked.filter((u) => u !== url));
                        await done();
                      })
                    }
                  >
                    <X />
                  </button>
                </div>
              ))}
            </>
          ) : action === "delete" ? (
            <p>
              Move all chats and saved websites from “{current.name}” to General
              and remove this workspace?
            </p>
          ) : (
            <input
              name="name"
              required
              maxLength={60}
              placeholder="Workspace name"
              aria-label="Workspace name"
              defaultValue={action === "rename" ? current.name : ""}
            />
          )}
          {error && <p role="alert">{error}</p>}
          <div className="projectButtons">
            <button type="button" onClick={close}>
              Cancel
            </button>
            <button
              className="primary"
              disabled={
                action === "sources"
                  ? !checked.length
                  : moving && projects.length === 1
              }
            >
              {moving
                ? "Move chat"
                : {
                    create: "Create",
                    rename: "Save",
                    delete: "Move and remove",
                    sources: "Start chat",
                  }[action]}
            </button>
          </div>
        </fieldset>
      </form>
    </dialog>
  );
}

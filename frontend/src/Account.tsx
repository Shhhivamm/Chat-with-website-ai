import { useEffect, useRef, useState } from "react";
import { Cloud, HardDrive, LogIn, LogOut, UserRound, X } from "lucide-react";
import { request, setIdentity } from "./api";

type Profile = {
  user: { id: string; name: string; email: string; demo?: boolean } | null;
  demoEnabled: boolean;
  required: boolean;
  cloud: boolean;
  googleClientId?: string;
  googleNonce?: string;
};

type GoogleIdentity = {
  initialize(config: {
    client_id: string;
    nonce: string;
    callback: (result: { credential: string }) => void;
  }): void;
  renderButton(
    container: HTMLElement,
    options: { theme: string; text: string; size: string },
  ): void;
};

function GoogleButton({
  clientId,
  nonce,
  onCredential,
}: {
  clientId: string;
  nonce: string;
  onCredential: (token: string) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState(false);
  const callback = useRef(onCredential);
  callback.current = onCredential;
  useEffect(() => {
    const node = container.current!;
    const sdk = () =>
      (window as Window & { google?: { accounts?: { id?: GoogleIdentity } } })
        .google?.accounts?.id;
    let active = true;
    function render() {
      if (!active) return;
      const id = sdk();
      if (!id) return setFailed(true);
      id.initialize({
        client_id: clientId,
        nonce,
        callback: ({ credential }) => {
          if (active) callback.current(credential);
        },
      });
      id.renderButton(node, {
        theme: "outline",
        text: "continue_with",
        size: "large",
      });
    }
    const script = document.createElement("script");
    if (sdk()) render();
    else {
      script.src = "https://accounts.google.com/gsi/client";
      script.async = true;
      script.onload = render;
      script.onerror = () => setFailed(true);
      document.head.appendChild(script);
    }
    return () => {
      active = false;
      script.remove();
      node.replaceChildren();
    };
  }, [clientId, nonce]);
  return (
    <div style={{ display: "grid", justifyItems: "center", gap: 8 }}>
      <div ref={container} />
      <small>
        {failed
          ? "Google sign-in unavailable. Use email below."
          : "or use email"}
      </small>
    </div>
  );
}
export function AccountGate({
  children,
}: {
  children: (profile: Profile) => React.ReactNode;
}) {
  const [profile, setProfile] = useState<Profile>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    request("account")
      .then((r) => r.json())
      .then((p: Profile) => {
        setIdentity(p.user?.id || "local");
        setProfile(p);
      })
      .catch(() => setFailed(true));
    function changed(e: StorageEvent) {
      if (e.key === "webmind.session") location.reload();
    }
    window.addEventListener("storage", changed);
    return () => window.removeEventListener("storage", changed);
  }, []);
  if (!profile)
    return (
      <div className="app dark accountGate">
        {failed ? (
          <button onClick={() => location.reload()}>
            Connection failed. Retry
          </button>
        ) : (
          "Opening WebMind AI…"
        )}
      </div>
    );
  return children(profile);
}

export function sessionChanged() {
  localStorage.setItem("webmind.session", String(Date.now()));
  location.reload();
}

export function AccountForm({
  resumeChat,
  initialRegister = false,
  profile,
  close,
}: {
  profile: Profile;
  initialRegister?: boolean;
  resumeChat?: string;
  close?: () => void;
}) {
  const demo = profile.user?.demo ? profile.user : null;
  const [register, setRegister] = useState(initialRegister || !!demo);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function authenticate(action: string, data: object) {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const response = await request(
        "account/" + action,
        "POST",
        demo ? { ...data, upgrade: true } : data,
      );
      if (demo) {
        const { id } = await response.json();
        const project = localStorage.getItem("webmind.project." + demo.id);
        if (project) localStorage.setItem("webmind.project." + id, project);
        localStorage.removeItem("webmind.project." + demo.id);
        if (resumeChat)
          window.history.replaceState(null, "", "#workspace/" + resumeChat);
      }
      sessionChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sign-in failed.");
      setBusy(false);
    }
  }
  return (
    <form
      className="accountForm"
      onSubmit={(e) => {
        e.preventDefault();
        authenticate(
          register ? "register" : "login",
          Object.fromEntries(new FormData(e.currentTarget)),
        );
      }}
    >
      {close && (
        <button type="button" aria-label="Close" onClick={close}>
          <X />
        </button>
      )}
      <h2>{register ? "Create your account" : "Sign in to WebMind AI"}</h2>
      <p>
        {demo
          ? "Keep your chats, sources and workspaces. Choose an email that’s new to WebMind."
          : profile.cloud
            ? "Access your saved research across devices."
            : "This account stores research on this server. Your local workspace stays separate."}
      </p>
      {profile.googleClientId && profile.googleNonce && (
        <GoogleButton
          clientId={profile.googleClientId}
          nonce={profile.googleNonce}
          onCredential={(credential) => authenticate("google", { credential })}
        />
      )}
      {register && (
        <label>
          Display name
          <input name="name" autoComplete="name" maxLength={60} required />
        </label>
      )}
      <label>
        Email
        <input
          name="email"
          type="email"
          autoComplete="email"
          maxLength={254}
          required
        />
      </label>
      <label>
        Password
        <input
          name="password"
          type="password"
          placeholder="At least 10 characters"
          minLength={10}
          maxLength={256}
          autoComplete={register ? "new-password" : "current-password"}
          required
        />
      </label>
      {error && <p role="alert">{error}</p>}
      <button className="primary wide" disabled={busy}>
        {busy ? "Please wait…" : register ? "Create account" : "Sign in"}
      </button>
      {!demo && (
        <button
          type="button"
          className="wide"
          disabled={busy}
          onClick={() => {
            setRegister(!register);
            setError("");
          }}
        >
          {register ? "Already registered? Sign in" : "Create an account"}
        </button>
      )}
    </form>
  );
}

export function DemoSignup({
  profile,
  busy = false,
  resumeChat,
}: {
  profile: Profile;
  busy?: boolean;
  resumeChat?: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [open, setOpen] = useState(false);
  if (!profile.user?.demo) return null;
  return (
    <>
      <button
        className="primary demoSignup"
        disabled={busy}
        onClick={() => {
          setOpen(true);
          dialog.current?.showModal();
        }}
      >
        Sign up
      </button>
      <dialog
        ref={dialog}
        className="accountDialog"
        onClose={() => setOpen(false)}
      >
        {open && (
          <AccountForm
            profile={profile}
            resumeChat={resumeChat}
            close={() => dialog.current?.close()}
          />
        )}
      </dialog>
    </>
  );
}

export function AccountMenu({
  profile,
  busy,
}: {
  profile: Profile;
  busy: boolean;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const { user, cloud } = profile;
  return (
    <>
      <button
        className="accountButton"
        disabled={busy}
        onClick={() => dialog.current?.showModal()}
      >
        {user ? <UserRound /> : <LogIn />}
        <span>
          {user?.name || "Sign in"}
          <small>
            {user?.demo
              ? "Temporary demo"
              : cloud
                ? "Cloud storage"
                : user
                  ? "Account on this server"
                  : "Local workspace"}
          </small>
        </span>
        {cloud ? <Cloud /> : <HardDrive />}
      </button>
      <dialog ref={dialog} className="accountDialog">
        {user ? (
          <>
            <button aria-label="Close" onClick={() => dialog.current?.close()}>
              <X />
            </button>
            <h2>{user.name}</h2>
            {!user.demo && <p>{user.email}</p>}
            <p>
              {user.demo
                ? "This one-hour demo ends when you sign out. Your demo chats and projects will be deleted."
                : cloud
                  ? "Chats and projects sync through PostgreSQL."
                  : "Your research is saved in this server’s local database."}
            </p>
            {error && <p role="alert">{error}</p>}
            <button
              className="outline wide"
              onClick={async () => {
                try {
                  await request("account/logout", "POST");
                  if (user.demo) window.history.replaceState(null, "", "/");
                  sessionChanged();
                } catch {
                  setError("Sign-out failed. Try again.");
                }
              }}
            >
              <LogOut />
              {user.demo ? "Exit demo" : "Sign out"}
            </button>
          </>
        ) : (
          <AccountForm
            profile={profile}
            close={() => dialog.current?.close()}
          />
        )}
      </dialog>
    </>
  );
}

export type { Profile };

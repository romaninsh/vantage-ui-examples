import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useConnection } from "@vantage-ui/client/react";
import { call, colorFor, initials, ME_KEY, setMediaCookie, signOut, TOKEN_KEY, useDb, useMe } from "./db";

// DEMO ONLY: the sample users and password from tests/seed.sql, so a demo can sign in
// with one click. They are not secrets; a real deployment removes this list.
const DEMO_PASSWORD = "flags-demo-pw";
const DEMO_USERS = [
  { id: 1, login: "ada", name: "Ada Admin", note: "admin" },
  { id: 2, login: "ben", name: "Ben Brook", note: "reports ticket 1" },
  { id: 3, login: "cleo", name: "Cleo Croft", note: "member of ticket 1" },
  { id: 4, login: "dan", name: "Dan Doyle", note: "on no ticket" },
];

/** The token the media cookie was last set for, in this tab. */
let cookieFor: string | null = null;

/** Signed out, the API only runs `sign_in`: show the form until a session loads.
 *  Signed in, the pages wait for the media cookie, so no image asks without it. */
export function SignInGate({ children }: { children: ReactNode }) {
  const { status, error } = useConnection();
  const me = useMe();
  const token = me ? sessionStorage.getItem(TOKEN_KEY) : null;
  const [, setCookieSet] = useState<string | null>(cookieFor);
  const [cookieError, setCookieError] = useState<string | null>(null);
  useEffect(() => {
    setCookieError(null);
    if (!token || cookieFor === token) return;
    let live = true;
    setMediaCookie(token)
      .then(() => {
        cookieFor = token;
        if (live) setCookieSet(token);
      })
      .catch((e: Error) => live && setCookieError(e.message));
    return () => {
      live = false;
    };
  }, [token]);
  if (status === "protocol_mismatch") return <p role="alert">This page is out of date. Reload it. ({error})</p>;
  if (me && cookieError) return <CookieFailed message={cookieError} />;
  if (me && token === cookieFor) return <>{children}</>;
  if (me || status === "connecting") return <p className="page">Connecting…</p>;
  return <SignIn refused={status === "refused" ? error : null} />;
}

/** The media cookie couldn't be set: say why and offer a way out. */
function CookieFailed({ message }: { message: string }) {
  const db = useDb();
  return (
    <div className="page">
      <p className="error" role="alert">{message}</p>
      <button type="button" onClick={() => void signOut(db)}>Sign out</button>
    </div>
  );
}

function SignIn({ refused }: { refused: string | null | undefined }) {
  const db = useDb();
  const [login, setLogin] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function signIn(l: string, p: string) {
    setBusy(true);
    setError(null);
    try {
      if (refused) {
        // A refused token is final: go back to the anonymous connection first.
        sessionStorage.removeItem(TOKEN_KEY);
        await db.reconnect();
      }
      const r = await call<{ token: string; uid: string | number; name: string }>(db, "sign_in", { login: l, password: p });
      sessionStorage.setItem(TOKEN_KEY, r.token);
      sessionStorage.setItem(ME_KEY, JSON.stringify({ id: String(r.uid), name: r.name }));
      const c = await db.reconnect();
      if (c.halted) setError(c.error ?? "Sign-in refused");
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void signIn(login, password);
  };

  return (
    <div className="signin-wrap">
      <form className="signin" onSubmit={submit}>
        <h1>Tickets</h1>
        <label htmlFor="login">Login</label>
        <input id="login" value={login} onChange={(e) => setLogin(e.target.value)} autoFocus />
        <label htmlFor="password">Password</label>
        <input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} />
        <div className="actions">
          <button className="primary" type="submit" disabled={busy || !login || !password}>Sign in</button>
        </div>
        {(error || refused) && <p className="error" role="alert">{error ?? refused}</p>}
      </form>
      <aside className="demo" aria-label="Demo users">
        <h3>Demo users</h3>
        <p className="hint">Sample data only. Click one to sign in as them.</p>
        {DEMO_USERS.map((u) => (
          <button
            key={u.login}
            type="button"
            className="demo-user"
            disabled={busy}
            onClick={() => {
              setLogin(u.login);
              setPassword(DEMO_PASSWORD);
              void signIn(u.login, DEMO_PASSWORD);
            }}
          >
            <span className="avatar" style={{ background: colorFor(u.id), marginLeft: 0 }}>{initials(u.name)}</span>
            <span>
              <strong>{u.name}</strong>
              <span className="hint"> {u.note}</span>
            </span>
          </button>
        ))}
      </aside>
    </div>
  );
}

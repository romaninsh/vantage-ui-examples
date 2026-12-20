-- peak: anonymous leads from website traffic. No names, no contact details: ever (rule 2).

CREATE TABLE lead (
  id         TEXT PRIMARY KEY,
  first_seen INTEGER NOT NULL,
  visits     INTEGER NOT NULL,
  pages      INTEGER NOT NULL
);

-- The backend-for-frontend session (DESIGN.md D2). The browser holds a random cookie;
-- dir's tokens stay here and are re-introspected on every request.
CREATE TABLE session (
  id            TEXT PRIMARY KEY,           -- sha256 of the cookie value
  access_token  TEXT NOT NULL,              -- dir-issued, opaque, aud=peak
  refresh_token TEXT NOT NULL,
  created_at    INTEGER NOT NULL,
  idle_expires_at INTEGER NOT NULL          -- pushed forward on each request (SESSION_IDLE_SECONDS)
);

-- Pending sign-ins: state, nonce and PKCE verifier between /login and /callback. An attempt
-- belongs to the browser that started it: /login sets `__Host-peak_login` to a random value
-- and stores its hash here, and /callback accepts the attempt only with that cookie
-- (no login CSRF: nobody can finish a sign-in they started in someone else's browser).
CREATE TABLE login_attempt (
  state           TEXT PRIMARY KEY,
  browser_binding TEXT NOT NULL,            -- sha256 of the __Host-peak_login cookie value
  nonce           TEXT NOT NULL,
  code_verifier   TEXT NOT NULL,
  return_to       TEXT NOT NULL,
  expires_at      INTEGER NOT NULL
);

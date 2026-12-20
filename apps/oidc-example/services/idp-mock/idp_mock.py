"""idp-mock: the external OpenID Provider (README.md). Every key, code and token is in memory;
the seed database is read once at start and is the state /_test/reset goes back to."""

from __future__ import annotations

import base64
import copy
import hashlib
import hmac
import json
import os
import re
import secrets
import socket
import sqlite3
import ssl
import sys
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote_plus, urlencode, urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = os.environ["ISSUER"].rstrip("/")
DB = os.environ["DB"]
PUBLIC_BIND = os.environ["PUBLIC_BIND"]
BACKCHANNEL_BIND = os.environ["BACKCHANNEL_BIND"]
TEST_BIND = os.environ["TEST_BIND"]
# dir reaches /token, /userinfo and the keys here; browsers never do.
BACKCHANNEL = f"http://{BACKCHANNEL_BIND}"

CODE_SECONDS = 60
ID_TOKEN_SECONDS = 300
ACCESS_TOKEN_SECONDS = 300
MAX_BODY = 64 * 1024


# ---- keys ------------------------------------------------------------------------------------

def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _uint(n: int) -> str:
    return b64url(n.to_bytes((n.bit_length() + 7) // 8, "big"))


class SigningKey:
    """RSA 2048, generated at start, never written anywhere. `kid` is the RFC 7638 thumbprint."""

    def __init__(self) -> None:
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        numbers = self.private.public_key().public_numbers()
        public = {"e": _uint(numbers.e), "kty": "RSA", "n": _uint(numbers.n)}
        self.kid = b64url(hashlib.sha256(json.dumps(public, separators=(",", ":")).encode()).digest())
        self.jwk = {**public, "kid": self.kid, "use": "sig", "alg": "RS256"}

    def sign(self, claims: dict) -> str:
        return jwt.encode(claims, self.private, algorithm="RS256", headers={"kid": self.kid})


KEY = SigningKey()


# ---- state -----------------------------------------------------------------------------------

def load_seed(path: str) -> dict:
    """Read the seed once. immutable=1: the file's directory is read-only, so no journal or lock."""
    con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    try:
        accounts = {
            sub: {"email": email, "email_verified": bool(verified), "name": name}
            for sub, email, verified, name in con.execute("SELECT sub, email, email_verified, name FROM account")
        }
        clients = {
            cid: {"secret_hash": h, "redirect_uri": uri}
            for cid, h, uri in con.execute("SELECT client_id, client_secret_hash, redirect_uri FROM client")
        }
        codes = {
            code: {"client_id": cid, "sub": sub, "redirect_uri": uri, "code_challenge": ch, "nonce": nonce,
                   "scope": "openid", "expires_at": exp, "used_at": used}
            for code, cid, sub, uri, ch, nonce, exp, used in con.execute(
                "SELECT code, client_id, sub, redirect_uri, code_challenge, nonce, expires_at, used_at FROM auth_code")
        }
    finally:
        con.close()
    return {"accounts": accounts, "clients": clients, "codes": codes, "access_tokens": {}}


SEED = load_seed(DB)
LOCK = threading.Lock()
STATE = copy.deepcopy(SEED)


def reset() -> None:
    global STATE
    with LOCK:
        STATE = copy.deepcopy(SEED)


def sub_order(sub: str) -> tuple[int, str]:
    """Numeric order for Google-style numeric subs."""
    return (len(sub), sub)


def find_account(login: str) -> str | None:
    """X-Mock-Login: `sub:<sub>` exactly, or `<email>` -> that address's lowest sub."""
    accounts = STATE["accounts"]
    if login.startswith("sub:"):
        sub = login[4:]
        return sub if sub in accounts else None
    matches = [sub for sub, a in accounts.items() if a["email"] == login]
    return min(matches, key=sub_order) if matches else None


# ---- HTTP plumbing ---------------------------------------------------------------------------

class HttpError(Exception):
    def __init__(self, status: int, error: str, description: str = "", headers: dict | None = None):
        super().__init__(error)
        self.status, self.error, self.description, self.headers = status, error, description, headers or {}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "idp-mock"
    sys_version = ""
    timeout = 30

    def do_GET(self) -> None:
        self.dispatch("GET")

    def do_POST(self) -> None:
        self.dispatch("POST")

    def do_DELETE(self) -> None:
        self.dispatch("DELETE")

    def dispatch(self, method: str) -> None:
        parts = urlsplit(self.path)
        self.query = {k: v[0] for k, v in parse_qs(parts.query, keep_blank_values=True).items()}
        try:
            self._body = self._read_body()
            for m, pattern, func in self.server.routes:
                match = re.fullmatch(pattern, parts.path)
                if match and m == method:
                    func(self, *match.groups())
                    return
            if any(re.fullmatch(p, parts.path) for _, p, _ in self.server.routes):
                raise HttpError(405, "method_not_allowed")
            raise HttpError(404, "not_found")
        except HttpError as e:
            body = {"error": e.error}
            if e.description:
                body["error_description"] = e.description
            self.send_json(e.status, body, e.headers)
        except Exception as e:  # noqa: BLE001 - one place answers 500; values aren't logged
            sys.stderr.write(f"{self.server.name}: {type(e).__name__}\n{''.join(traceback.format_tb(e.__traceback__))}")
            self.send_json(500, {"error": "server_error"})

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise HttpError(413, "invalid_request", "body too large")
        return self.rfile.read(length) if length else b""

    def form(self) -> dict[str, str]:
        if not self.headers.get("Content-Type", "").startswith("application/x-www-form-urlencoded"):
            raise HttpError(400, "invalid_request", "expected application/x-www-form-urlencoded")
        return {k: v[0] for k, v in parse_qs(self._body.decode(), keep_blank_values=True).items()}

    def json_body(self) -> dict:
        if not self._body:
            return {}
        try:
            body = json.loads(self._body)
        except ValueError:
            raise HttpError(400, "invalid_request", "body is not JSON") from None
        if not isinstance(body, dict):
            raise HttpError(400, "invalid_request", "body must be a JSON object")
        return body

    def send(self, status: int, body: bytes = b"", headers: dict | None = None) -> None:
        self.send_response(status)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body and self.command != "HEAD":
            self.wfile.write(body)

    def send_json(self, status: int, obj, headers: dict | None = None) -> None:
        self.send(status, json.dumps(obj).encode(), {"Content-Type": "application/json", **(headers or {})})

    def redirect(self, url: str) -> None:
        self.send(302, b"", {"Location": url, "Cache-Control": "no-store"})

    def log_request(self, code="-", size="-") -> None:
        # Path only: queries and bodies can carry codes and tokens.
        sys.stderr.write(f"{self.server.name} {self.command} {urlsplit(self.path).path} {code}\n")

    def log_message(self, format: str, *args) -> None:
        sys.stderr.write(f"{self.server.name}: {format % args}\n")


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, name: str, bind: str, routes: list, tls: ssl.SSLContext | None = None) -> None:
        self.name, self.routes, self.tls = name, routes, tls
        host, port = bind.rsplit(":", 1)
        super().__init__((resolve(host), int(port)), Handler)

    def finish_request(self, request, client_address) -> None:
        if self.tls is None:
            super().finish_request(request, client_address)
            return
        request.settimeout(10)
        try:
            conn = self.tls.wrap_socket(request, server_side=True)
        except (ssl.SSLError, OSError):
            return
        try:
            self.RequestHandlerClass(conn, client_address, self)
        finally:
            conn.close()


def resolve(host: str) -> str:
    """The address of this network alias: the listener binds there only."""
    for _ in range(50):
        try:
            return socket.gethostbyname(host)
        except socket.gaierror:
            time.sleep(0.1)
    sys.exit(f"cannot resolve {host}: is the container on that network?")


def tls_context() -> ssl.SSLContext | None:
    cert, key = os.environ.get("TLS_CERT"), os.environ.get("TLS_KEY")
    if not (cert and key):
        return None
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, key)
    return ctx


def serve(servers: list[Server]) -> None:
    for s in servers:
        host, port = s.server_address[:2]
        sys.stderr.write(f"{s.name} listening on {host}:{port}{' (TLS)' if s.tls else ''}\n")
        threading.Thread(target=s.serve_forever, name=s.name, daemon=True).start()
    threading.Event().wait()


# ---- endpoints ---------------------------------------------------------------------------------

def discovery(jwks_base: str) -> dict:
    return {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{BACKCHANNEL}/token",
        "userinfo_endpoint": f"{BACKCHANNEL}/userinfo",
        "jwks_uri": f"{jwks_base}/jwks",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code"],
        "subject_types_supported": ["public"],
        "scopes_supported": ["openid", "email", "profile"],
        "claims_supported": ["iss", "aud", "sub", "email", "email_verified", "name", "nonce", "iat", "exp"],
        "code_challenge_methods_supported": ["S256"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "token_endpoint_auth_methods_supported": ["client_secret_basic"],
    }


def get_public_discovery(h: Handler) -> None:
    h.send_json(200, discovery(ISSUER))


def get_backchannel_discovery(h: Handler) -> None:
    h.send_json(200, discovery(BACKCHANNEL))


def get_jwks(h: Handler) -> None:
    h.send_json(200, {"keys": [KEY.jwk]})


def get_authorize(h: Handler) -> None:
    q = h.query
    with LOCK:
        client = STATE["clients"].get(q.get("client_id", ""))
    if client is None:
        raise HttpError(400, "invalid_request", "unknown client_id")
    redirect_uri = q.get("redirect_uri")
    if redirect_uri != client["redirect_uri"]:
        raise HttpError(400, "invalid_request", "redirect_uri is not registered for this client")

    def fail(error: str, description: str) -> None:
        params = {"error": error, "error_description": description}
        if "state" in q:
            params["state"] = q["state"]
        h.redirect(with_query(redirect_uri, params))

    if q.get("response_type") != "code":
        return fail("unsupported_response_type", "only response_type=code")
    if "openid" not in q.get("scope", "").split():
        return fail("invalid_scope", "scope must contain openid")
    if not q.get("state"):
        return fail("invalid_request", "state is required")
    if not q.get("nonce"):
        return fail("invalid_request", "nonce is required")
    if not q.get("code_challenge"):
        return fail("invalid_request", "code_challenge is required")
    if q.get("code_challenge_method") != "S256":
        return fail("invalid_request", "code_challenge_method must be S256")

    login = h.headers.get("X-Mock-Login")
    if not login:
        raise HttpError(400, "login_required", "no X-Mock-Login header")
    with LOCK:
        sub = find_account(login)
        if sub is None:
            raise HttpError(400, "login_required", "no account for X-Mock-Login")
        code = secrets.token_urlsafe(32)
        STATE["codes"][code] = {
            "client_id": q["client_id"], "sub": sub, "redirect_uri": redirect_uri,
            "code_challenge": q["code_challenge"], "nonce": q["nonce"], "scope": q["scope"],
            "expires_at": int(time.time()) + CODE_SECONDS, "used_at": None,
        }
    h.redirect(with_query(redirect_uri, {"code": code, "state": q["state"]}))


def with_query(url: str, params: dict) -> str:
    return f"{url}{'&' if urlsplit(url).query else '?'}{urlencode(params)}"


def client_from_basic(h: Handler) -> str:
    unauthorized = HttpError(401, "invalid_client", "client_secret_basic required",
                             {"WWW-Authenticate": 'Basic realm="idp-mock"'})
    auth = h.headers.get("Authorization", "")
    if not auth.lower().startswith("basic "):
        raise unauthorized
    try:
        raw = base64.b64decode(auth[6:].strip(), validate=True).decode()
        cid, secret = raw.split(":", 1)
    except ValueError:
        raise unauthorized from None
    # RFC 6749 2.3.1: both parts are form-urlencoded before base64.
    cid, secret = unquote_plus(cid), unquote_plus(secret)
    with LOCK:
        client = STATE["clients"].get(cid)
    given = hashlib.sha256(secret.encode()).hexdigest()
    if client is None or not hmac.compare_digest(given, client["secret_hash"]):
        raise unauthorized
    return cid


def post_token(h: Handler) -> None:
    form = h.form()
    cid = client_from_basic(h)
    if form.get("grant_type") != "authorization_code":
        raise HttpError(400, "unsupported_grant_type", "only authorization_code")
    now = int(time.time())
    with LOCK:
        entry = STATE["codes"].get(form.get("code", ""))
        if entry is None or entry["client_id"] != cid:
            raise HttpError(400, "invalid_grant", "unknown code")
        if entry["used_at"] is not None:
            raise HttpError(400, "invalid_grant", "code already used")
        entry["used_at"] = now   # any redemption attempt burns the code
        if entry["expires_at"] < now:
            raise HttpError(400, "invalid_grant", "code expired")
        if form.get("redirect_uri") != entry["redirect_uri"]:
            raise HttpError(400, "invalid_grant", "redirect_uri does not match")
        verifier = form.get("code_verifier", "")
        if not verifier or not hmac.compare_digest(b64url(hashlib.sha256(verifier.encode()).digest()),
                                                   entry["code_challenge"]):
            raise HttpError(400, "invalid_grant", "code_verifier does not match")
        account = STATE["accounts"].get(entry["sub"])
        if account is None:
            raise HttpError(400, "invalid_grant", "account is gone")
        access_token = secrets.token_urlsafe(32)
        STATE["access_tokens"][access_token] = {"sub": entry["sub"], "expires_at": now + ACCESS_TOKEN_SECONDS}
        claims = {
            "iss": ISSUER, "aud": cid, "sub": entry["sub"],
            "email": account["email"], "email_verified": account["email_verified"], "name": account["name"],
            "iat": now, "exp": now + ID_TOKEN_SECONDS,
        }
        if entry["nonce"]:
            claims["nonce"] = entry["nonce"]
    h.send_json(200, {
        "access_token": access_token, "token_type": "Bearer", "expires_in": ACCESS_TOKEN_SECONDS,
        "id_token": KEY.sign(claims), "scope": entry["scope"],
    }, {"Cache-Control": "no-store", "Pragma": "no-cache"})


def get_userinfo(h: Handler) -> None:
    auth = h.headers.get("Authorization", "")
    challenge = {"WWW-Authenticate": 'Bearer error="invalid_token"'}
    if not auth.lower().startswith("bearer "):
        raise HttpError(401, "invalid_token", headers=challenge)
    with LOCK:
        entry = STATE["access_tokens"].get(auth[7:].strip())
        if entry is None or entry["expires_at"] < time.time():
            raise HttpError(401, "invalid_token", headers=challenge)
        sub = entry["sub"]
        account = STATE["accounts"].get(sub)
    if account is None:
        raise HttpError(401, "invalid_token", headers=challenge)
    h.send_json(200, {"sub": sub, **account}, {"Cache-Control": "no-store"})


def post_test_account(h: Handler, sub: str) -> None:
    body = h.json_body()
    unknown = body.keys() - {"email", "email_verified"}
    if unknown or not body:
        raise HttpError(400, "invalid_request", "only email and email_verified can change")
    if "email" in body and not (isinstance(body["email"], str) and body["email"]):
        raise HttpError(400, "invalid_request", "email must be a non-empty string")
    if "email_verified" in body and not isinstance(body["email_verified"], bool):
        raise HttpError(400, "invalid_request", "email_verified must be a boolean")
    with LOCK:
        account = STATE["accounts"].get(sub)
        if account is None:
            raise HttpError(404, "not_found", "no such account")
        account.update(body)
        result = {"sub": sub, **account}
    h.send_json(200, result)


def post_test_reset(h: Handler) -> None:
    reset()
    h.send_json(200, {"status": "reset"})


def main() -> None:
    public = [
        ("GET", r"/\.well-known/openid-configuration", get_public_discovery),
        ("GET", r"/jwks", get_jwks),
        ("GET", r"/authorize", get_authorize),
    ]
    backchannel = [
        ("GET", r"/\.well-known/openid-configuration", get_backchannel_discovery),
        ("GET", r"/jwks", get_jwks),
        ("POST", r"/token", post_token),
        ("GET", r"/userinfo", get_userinfo),
    ]
    test = [
        ("POST", r"/_test/accounts/([^/]+)", post_test_account),
        ("POST", r"/_test/reset", post_test_reset),
    ]
    tls = tls_context()
    serve([
        Server("public", PUBLIC_BIND, public, tls),
        Server("backchannel", BACKCHANNEL_BIND, backchannel, tls),
        Server("test", TEST_BIND, test),
    ])


if __name__ == "__main__":
    main()

"""gha-mock: GitHub Actions' OIDC token issuer (README.md). Stateless: the signing keys are
generated at start and live in memory; the harness asks for the token a workflow run would get."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import secrets
import socket
import ssl
import sys
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = os.environ["ISSUER"].rstrip("/")
PUBLIC_BIND = os.environ["PUBLIC_BIND"]
TEST_BIND = os.environ["TEST_BIND"]

TOKEN_SECONDS = 300
MAX_BODY = 64 * 1024
CLAIMS_SUPPORTED = [
    "sub", "aud", "exp", "iat", "iss", "jti", "nbf", "ref", "sha", "repository", "repository_id",
    "repository_owner", "repository_owner_id", "run_id", "run_attempt", "actor", "workflow",
    "workflow_ref", "job_workflow_ref", "event_name", "ref_type", "environment", "runner_environment",
]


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

    def sign(self, claims: dict, kid: str | None = None) -> str:
        return jwt.encode(claims, self.private, algorithm="RS256", headers={"kid": kid or self.kid})


KEY = SigningKey()
# Not published. Forged tokens carry the published key's kid, so only the signature gives them away.
FORGE_KEY = SigningKey()


def run_claims() -> dict:
    """The token a scheduled run of acme/lead-feeds' ingest workflow on main gets (README.md)."""
    now = int(time.time())
    workflow_ref = "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/main"
    return {
        "iss": ISSUER,
        "aud": "https://dir.localtest.me",
        "sub": "repo:acme/lead-feeds:environment:lead-ingest",
        "environment": "lead-ingest",
        "repository": "acme/lead-feeds", "repository_id": "880001",
        "repository_owner": "acme", "repository_owner_id": "770001",
        "ref": "refs/heads/main", "ref_type": "branch", "sha": secrets.token_hex(20),
        "workflow": "ingest", "workflow_ref": workflow_ref, "job_workflow_ref": workflow_ref,
        "event_name": "schedule", "runner_environment": "github-hosted",
        "run_id": str(secrets.randbelow(9 * 10**9) + 10**9), "run_attempt": "1", "actor": "github-actions[bot]",
        "jti": str(uuid.uuid4()), "iat": now, "nbf": now, "exp": now + TOKEN_SECONDS,
    }


class HttpError(Exception):
    def __init__(self, status: int, error: str, description: str = ""):
        super().__init__(error)
        self.status, self.error, self.description = status, error, description


def token_from(body: dict, key: SigningKey) -> str:
    changes = body.get("claims", {})
    if not isinstance(changes, dict):
        raise HttpError(400, "invalid_request", "claims must be a JSON object")
    claims = run_claims()
    for name, value in changes.items():
        if value is None:
            claims.pop(name, None)
        else:
            claims[name] = value
    return key.sign(claims, kid=KEY.kid)


# ---- HTTP plumbing ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "gha-mock"
    sys_version = ""
    timeout = 30

    def do_GET(self) -> None:
        self.dispatch("GET")

    def do_POST(self) -> None:
        self.dispatch("POST")

    def dispatch(self, method: str) -> None:
        path = urlsplit(self.path).path
        try:
            self._body = self._read_body()
            for m, pattern, func in self.server.routes:
                if m == method and re.fullmatch(pattern, path):
                    func(self)
                    return
            if any(re.fullmatch(p, path) for _, p, _ in self.server.routes):
                raise HttpError(405, "method_not_allowed")
            raise HttpError(404, "not_found")
        except HttpError as e:
            self.send_json(e.status, {"error": e.error, **({"error_description": e.description} if e.description else {})})
        except Exception as e:  # noqa: BLE001 - one place answers 500; values aren't logged
            sys.stderr.write(f"{self.server.name}: {type(e).__name__}\n{''.join(traceback.format_tb(e.__traceback__))}")
            self.send_json(500, {"error": "server_error"})

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_BODY:
            raise HttpError(413, "invalid_request", "body too large")
        return self.rfile.read(length) if length else b""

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

    def send_json(self, status: int, obj) -> None:
        body = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_request(self, code="-", size="-") -> None:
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

def get_discovery(h: Handler) -> None:
    h.send_json(200, {
        "issuer": ISSUER,
        "jwks_uri": f"{ISSUER}/.well-known/jwks",
        "subject_types_supported": ["public", "pairwise"],
        "response_types_supported": ["id_token"],
        "claims_supported": CLAIMS_SUPPORTED,
        "id_token_signing_alg_values_supported": ["RS256"],
        "scopes_supported": ["openid"],
    })


def get_jwks(h: Handler) -> None:
    h.send_json(200, {"keys": [KEY.jwk]})


def post_test_tokens(h: Handler) -> None:
    h.send_json(200, {"token": token_from(h.json_body(), KEY)})


def post_test_forge(h: Handler) -> None:
    h.send_json(200, {"token": token_from(h.json_body(), FORGE_KEY)})


def main() -> None:
    public = [
        ("GET", r"/\.well-known/openid-configuration", get_discovery),
        ("GET", r"/\.well-known/jwks", get_jwks),
    ]
    test = [
        ("POST", r"/_test/tokens", post_test_tokens),
        ("POST", r"/_test/forge", post_test_forge),
    ]
    serve([
        Server("public", PUBLIC_BIND, public, tls_context()),
        Server("test", TEST_BIND, test),
    ])


if __name__ == "__main__":
    main()

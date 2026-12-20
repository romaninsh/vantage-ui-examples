"""kube-mock: the service-account token issuer, the kubelet's token projection and the
TokenReview API (README.md). Keys and tokens live in memory; the seed database is read once at
start and is the state /_test/reset goes back to."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
import re
import socket
import sqlite3
import ssl
import sys
import tempfile
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = os.environ["ISSUER"].rstrip("/")
DB = os.environ["DB"]
API_BIND = os.environ["API_BIND"]
TEST_BIND = os.environ["TEST_BIND"]
PROJECTED_ROOT = os.environ["PROJECTED_ROOT"]
API_BASE = f"https://{API_BIND}"
# The API server's own audience: what a caller's token must name to call TokenReview.
API_AUDIENCE = ISSUER

REFRESH_CAP = 24 * 3600       # the kubelet rewrites at 80 % of the lifetime or every 24 h
MAX_BODY = 64 * 1024
FILE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


# ---- keys ------------------------------------------------------------------------------------

def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _uint(n: int) -> str:
    return b64url(n.to_bytes((n.bit_length() + 7) // 8, "big"))


class SigningKey:
    """RSA 2048, generated at start, never written anywhere. `kid` is the RFC 7638 thumbprint."""

    def __init__(self) -> None:
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public = self.private.public_key()
        numbers = self.public.public_numbers()
        public = {"e": _uint(numbers.e), "kty": "RSA", "n": _uint(numbers.n)}
        self.kid = b64url(hashlib.sha256(json.dumps(public, separators=(",", ":")).encode()).digest())
        self.jwk = {**public, "kid": self.kid, "use": "sig", "alg": "RS256"}

    def sign(self, claims: dict, kid: str | None = None) -> str:
        return jwt.encode(claims, self.private, algorithm="RS256", headers={"kid": kid or self.kid})


KEY = SigningKey()
# Not in the JWKS. Forged tokens carry the real key's kid, so only the signature gives them away.
FORGE_KEY = SigningKey()


# ---- state -----------------------------------------------------------------------------------

def load_seed(path: str) -> dict:
    """Read the seed once. immutable=1: the file's directory is read-only, so no journal or lock."""
    con = sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)
    try:
        service_accounts = {(ns, name): uid for ns, name, uid in
                            con.execute("SELECT namespace, name, uid FROM service_account")}
        pods = {(ns, name): {"uid": uid, "service_account": sa, "deleted": deleted is not None}
                for ns, name, uid, sa, deleted in
                con.execute("SELECT namespace, name, uid, service_account, deleted_at FROM pod")}
        projections = [{"namespace": ns, "pod": pod, "path": p, "audience": aud, "expiration_seconds": exp}
                       for ns, pod, p, aud, exp in con.execute(
                           "SELECT namespace, pod, path, audience, expiration_seconds FROM projection "
                           "ORDER BY namespace, pod, path")]
        delegators = {(ns, sa) for ns, sa in con.execute("SELECT namespace, service_account FROM auth_delegator")}
    finally:
        con.close()
    for p in projections:
        if not FILE_NAME.fullmatch(p["path"]):
            sys.exit(f"projection {p['namespace']}/{p['pod']}: path {p['path']!r} is not a plain file name")
    return {"service_accounts": service_accounts, "pods": pods,
            "projections": projections, "delegators": delegators}


SEED = load_seed(DB)
LOCK = threading.RLock()
STATE = copy.deepcopy(SEED)
# jti -> (namespace, pod, pod uid) of every token signed with the real key, and the jtis that died
# with their pod. Neither is reset: a token that died with its pod stays dead, even when /_test/reset
# brings the pod back with its seeded uid.
ISSUED: dict[str, tuple[str, str, str]] = {}
DEAD: set[str] = set()
NEXT_DUE: dict[tuple[str, str, str], float] = {}


class HttpError(Exception):
    def __init__(self, status: int, error: str, description: str = "", body: dict | None = None):
        super().__init__(error)
        self.status, self.error, self.description, self.body = status, error, description, body


def issue(namespace: str, service_account: str, pod: str, audience, expiration_seconds: int,
          iat: int | None = None, key: SigningKey = KEY) -> str:
    with LOCK:
        sa_uid = STATE["service_accounts"].get((namespace, service_account))
        p = STATE["pods"].get((namespace, pod))
        if sa_uid is None:
            raise HttpError(404, "not_found", f"no service account {namespace}/{service_account}")
        if p is None:
            raise HttpError(404, "not_found", f"no pod {namespace}/{pod}")
        iat = int(time.time()) if iat is None else iat
        jti = str(uuid.uuid4())
        claims = {
            "iss": ISSUER,
            "sub": f"system:serviceaccount:{namespace}:{service_account}",
            "aud": audience if isinstance(audience, list) else [audience],
            "iat": iat, "nbf": iat, "exp": iat + expiration_seconds,
            "jti": jti,
            "kubernetes.io": {
                "namespace": namespace,
                "serviceaccount": {"name": service_account, "uid": sa_uid},
                "pod": {"name": pod, "uid": p["uid"]},
            },
        }
        if key is KEY:
            ISSUED[jti] = (namespace, pod, p["uid"])
            if p["deleted"]:
                DEAD.add(jti)
        return key.sign(claims, kid=KEY.kid)


# ---- projection (the kubelet) -------------------------------------------------------------------

def pod_dir(namespace: str, pod: str) -> str:
    return os.path.join(PROJECTED_ROOT, namespace, pod)


def write_atomic(directory: str, name: str, data: str) -> None:
    """Temp file in the same directory, then rename: a reader sees the old token or the new one."""
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=f".{name}.")
    try:
        with os.fdopen(fd, "w") as f:
            f.write(data)
        os.replace(tmp, os.path.join(directory, name))
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def project(namespace: str, pod: str) -> int:
    """Write fresh tokens for every projection of that pod. Returns how many."""
    written = 0
    with LOCK:
        for p in STATE["projections"]:
            if (p["namespace"], p["pod"]) != (namespace, pod):
                continue
            sa = STATE["pods"][(namespace, pod)]["service_account"]
            token = issue(namespace, sa, pod, p["audience"], p["expiration_seconds"])
            write_atomic(pod_dir(namespace, pod), p["path"], token)
            NEXT_DUE[(namespace, pod, p["path"])] = time.time() + min(0.8 * p["expiration_seconds"], REFRESH_CAP)
            written += 1
    return written


def project_all() -> None:
    with LOCK:
        for ns, pod in sorted({(p["namespace"], p["pod"]) for p in STATE["projections"]}):
            if not STATE["pods"][(ns, pod)]["deleted"]:
                project(ns, pod)


def projector() -> None:
    while True:
        time.sleep(1)
        try:
            with LOCK:
                now = time.time()
                due = sorted({(ns, pod) for (ns, pod, _), at in NEXT_DUE.items() if at <= now})
                for ns, pod in due:
                    if not STATE["pods"][(ns, pod)]["deleted"]:
                        project(ns, pod)
        except Exception as e:  # noqa: BLE001 - a kubelet that can't project is a broken cluster
            sys.stderr.write(f"projector: {type(e).__name__}: cannot rewrite projected tokens; exiting\n")
            os._exit(1)


def check_projection_dirs() -> None:
    """Every projection's directory must exist and be writable by us, or the cluster is broken."""
    for ns, pod in sorted({(p["namespace"], p["pod"]) for p in STATE["projections"]}):
        directory = pod_dir(ns, pod)
        try:
            fd, tmp = tempfile.mkstemp(dir=directory, prefix=".write-check.")
            os.close(fd)
            os.unlink(tmp)
        except OSError as e:
            try:
                st = os.stat(directory)
                owner = f"owned by {st.st_uid}:{st.st_gid}, mode {st.st_mode & 0o777:o}"
            except OSError:
                owner = "missing"
            sys.exit(f"kube-mock: projection directory {directory} is not writable by uid {os.getuid()} "
                     f"({owner}; {e.strerror}). Mount the pod's token volume there; an empty named volume "
                     f"takes the image's directory and its ownership.")


# ---- TokenReview -----------------------------------------------------------------------------

def review(token: str, audiences: list[str]) -> dict:
    """status of a TokenReview: signature, exp, nbf, audience, and the bound pod and service account
    still existing with the uids in the token."""
    def refused(why: str) -> dict:
        return {"authenticated": False, "error": why}

    try:
        claims = jwt.decode(token, KEY.public, algorithms=["RS256"], audience=audiences, issuer=ISSUER,
                            options={"require": ["iss", "sub", "aud", "exp", "iat", "nbf"]})
    except jwt.PyJWTError as e:
        return refused(f"invalid bearer token: {type(e).__name__}")
    k8s = claims.get("kubernetes.io")
    try:
        ns = k8s["namespace"]
        sa, sa_uid = k8s["serviceaccount"]["name"], k8s["serviceaccount"]["uid"]
        pod, pod_uid = k8s["pod"]["name"], k8s["pod"]["uid"]
    except (KeyError, TypeError):
        return refused("token is not bound to a pod")
    if claims["sub"] != f"system:serviceaccount:{ns}:{sa}":
        return refused("sub does not match the bound service account")
    with LOCK:
        if STATE["service_accounts"].get((ns, sa)) != sa_uid:
            return refused(f"service account {ns}/{sa} (uid {sa_uid}) no longer exists")
        p = STATE["pods"].get((ns, pod))
        if p is None or p["deleted"] or p["uid"] != pod_uid or claims.get("jti") in DEAD:
            return refused(f"pod {ns}/{pod} (uid {pod_uid}) no longer exists")
        if p["service_account"] != sa:
            return refused(f"pod {ns}/{pod} does not run as {sa}")
    token_aud = claims["aud"] if isinstance(claims["aud"], list) else [claims["aud"]]
    return {
        "authenticated": True,
        "user": {
            "username": claims["sub"],
            "uid": sa_uid,
            "groups": ["system:serviceaccounts", f"system:serviceaccounts:{ns}", "system:authenticated"],
            "extra": {
                "authentication.kubernetes.io/pod-name": [pod],
                "authentication.kubernetes.io/pod-uid": [pod_uid],
            },
        },
        "audiences": [a for a in audiences if a in token_aud],
    }


def k8s_status(code: int, reason: str, message: str) -> dict:
    return {"kind": "Status", "apiVersion": "v1", "metadata": {}, "status": "Failure",
            "message": message, "reason": reason, "code": code}


# ---- HTTP plumbing ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "kube-mock"
    sys_version = ""
    timeout = 30

    def do_GET(self) -> None:
        self.dispatch("GET")

    def do_POST(self) -> None:
        self.dispatch("POST")

    def do_DELETE(self) -> None:
        self.dispatch("DELETE")

    def dispatch(self, method: str) -> None:
        path = urlsplit(self.path).path
        try:
            self._body = self._read_body()
            for m, pattern, func in self.server.routes:
                match = re.fullmatch(pattern, path)
                if match and m == method:
                    func(self, *match.groups())
                    return
            if any(re.fullmatch(p, path) for _, p, _ in self.server.routes):
                raise HttpError(405, "method_not_allowed")
            raise HttpError(404, "not_found")
        except HttpError as e:
            body = e.body or {"error": e.error, **({"error_description": e.description} if e.description else {})}
            self.send_json(e.status, body)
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
        self.send_header("Cache-Control", "no-store")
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
        "jwks_uri": f"{API_BASE}/openid/v1/jwks",
        "response_types_supported": ["id_token"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
    })


def get_jwks(h: Handler) -> None:
    h.send_json(200, {"keys": [KEY.jwk]})


def post_tokenreview(h: Handler) -> None:
    auth = h.headers.get("Authorization", "")
    caller = review(auth[7:].strip(), [API_AUDIENCE]) if auth.lower().startswith("bearer ") else None
    if caller is None or not caller["authenticated"]:
        raise HttpError(403, "forbidden", body=k8s_status(
            403, "Forbidden", "tokenreviews.authentication.k8s.io is forbidden: the caller is not authenticated"))
    ns, sa = caller["user"]["username"].split(":")[2:4]
    if (ns, sa) not in STATE["delegators"]:
        raise HttpError(403, "forbidden", body=k8s_status(
            403, "Forbidden", f'tokenreviews.authentication.k8s.io is forbidden: User "{caller["user"]["username"]}" '
                              "cannot create resource \"tokenreviews\" in API group \"authentication.k8s.io\""))
    body = h.json_body()
    spec = body.get("spec")
    if (body.get("kind", "TokenReview") != "TokenReview" or not isinstance(spec, dict)
            or not isinstance(spec.get("token"), str) or not spec["token"]):
        raise HttpError(400, "bad_request", body=k8s_status(400, "BadRequest", "a TokenReview with spec.token"))
    audiences = spec.get("audiences") or [API_AUDIENCE]
    if not (isinstance(audiences, list) and all(isinstance(a, str) for a in audiences)):
        raise HttpError(400, "bad_request", body=k8s_status(400, "BadRequest", "spec.audiences is a list of strings"))
    h.send_json(201, {
        "kind": "TokenReview",
        "apiVersion": "authentication.k8s.io/v1",
        "metadata": {"creationTimestamp": None},
        "spec": {"token": spec["token"], "audiences": audiences},
        "status": review(spec["token"], audiences),
    })


def token_request(body: dict) -> dict:
    for field in ("namespace", "service_account", "pod"):
        if not isinstance(body.get(field), str) or not body[field]:
            raise HttpError(400, "invalid_request", f"{field} is required")
    audience = body.get("audience")
    if not (isinstance(audience, str) and audience) and not (
            isinstance(audience, list) and audience and all(isinstance(a, str) for a in audience)):
        raise HttpError(400, "invalid_request", "audience is a string or a list of strings")
    exp = body.get("expiration_seconds", 600)
    iat = body.get("iat")
    if not isinstance(exp, int) or exp <= 0 or (iat is not None and not isinstance(iat, int)):
        raise HttpError(400, "invalid_request", "expiration_seconds and iat are integers")
    return {"namespace": body["namespace"], "service_account": body["service_account"], "pod": body["pod"],
            "audience": audience, "expiration_seconds": exp, "iat": iat}


def post_test_tokens(h: Handler) -> None:
    h.send_json(200, {"token": issue(**token_request(h.json_body()))})


def post_test_forge(h: Handler) -> None:
    h.send_json(200, {"token": issue(**token_request(h.json_body()), key=FORGE_KEY)})


def known_pod(namespace: str, name: str) -> dict:
    p = STATE["pods"].get((namespace, name))
    if p is None:
        raise HttpError(404, "not_found", f"no pod {namespace}/{name}")
    return p


def delete_test_pod(h: Handler, namespace: str, name: str) -> None:
    with LOCK:
        p = known_pod(namespace, name)
        p["deleted"] = True
        DEAD.update(j for j, bound in ISSUED.items() if bound == (namespace, name, p["uid"]))
        uid = p["uid"]
    h.send_json(200, {"namespace": namespace, "name": name, "uid": uid, "deleted": True})


def post_test_pod(h: Handler, namespace: str, name: str) -> None:
    with LOCK:
        p = known_pod(namespace, name)
        if not p["deleted"]:
            # Recreating a live pod deletes it first, as `kubectl replace --force` would.
            DEAD.update(j for j, bound in ISSUED.items() if bound == (namespace, name, p["uid"]))
        p["uid"] = str(uuid.uuid4())
        p["deleted"] = False
        written = project(namespace, name)
        uid = p["uid"]
    h.send_json(200, {"namespace": namespace, "name": name, "uid": uid, "projected": written})


def post_test_rotate(h: Handler, namespace: str, name: str) -> None:
    with LOCK:
        if known_pod(namespace, name)["deleted"]:
            raise HttpError(409, "conflict", f"pod {namespace}/{name} is deleted")
        written = project(namespace, name)
    h.send_json(200, {"namespace": namespace, "name": name, "projected": written})


def post_test_reset(h: Handler) -> None:
    global STATE
    with LOCK:
        STATE = copy.deepcopy(SEED)
        NEXT_DUE.clear()
        project_all()
    h.send_json(200, {"status": "reset"})


def main() -> None:
    check_projection_dirs()
    project_all()
    threading.Thread(target=projector, name="projector", daemon=True).start()
    api = [
        ("GET", r"/\.well-known/openid-configuration", get_discovery),
        ("GET", r"/openid/v1/jwks", get_jwks),
        ("POST", r"/apis/authentication\.k8s\.io/v1/tokenreviews", post_tokenreview),
    ]
    test = [
        ("POST", r"/_test/tokens", post_test_tokens),
        ("POST", r"/_test/forge", post_test_forge),
        ("DELETE", r"/_test/pods/([^/]+)/([^/]+)", delete_test_pod),
        ("POST", r"/_test/pods/([^/]+)/([^/]+)", post_test_pod),
        ("POST", r"/_test/rotate/([^/]+)/([^/]+)", post_test_rotate),
        ("POST", r"/_test/reset", post_test_reset),
    ]
    serve([
        Server("api", API_BIND, api, tls_context()),
        Server("test", TEST_BIND, test),
    ])


if __name__ == "__main__":
    main()

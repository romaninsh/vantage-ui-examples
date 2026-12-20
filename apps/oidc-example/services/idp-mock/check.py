# Usage: docker compose exec -T idp-mock python - < services/idp-mock/check.py
"""idp-mock's code flow: public /authorize, then the back channel (/token, /userinfo), which only
dir reaches. Runs inside the idp-mock container, on both of its networks."""

import base64
import hashlib
import json
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request

import jwt

PUB = "http://idp-mock.pub-idp:8080"
BACK = "http://idp.egress:8080"
HOOKS = "http://idp-mock.hooks:8081"
REDIRECT = "https://dir.localtest.me/callback"
BASIC = {"Authorization": "Basic " + base64.b64encode(b"dir:dir-mock-secret").decode()}
failed = 0


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None


opener = urllib.request.build_opener(NoRedirect)


def call(method, url, data=None, headers=None, form=False):
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        r = opener.open(req, timeout=5)
    except urllib.error.HTTPError as e:
        r = e
    raw = r.read()
    return r.status, r.headers, (json.loads(raw) if raw else None)


def ok(cond, what):
    global failed
    failed += not cond
    print(("PASS " if cond else "FAIL ") + what)


def authorize(login, **override):
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    q = {"response_type": "code", "client_id": "dir", "redirect_uri": REDIRECT, "scope": "openid email",
         "state": secrets.token_urlsafe(16), "nonce": secrets.token_urlsafe(16),
         "code_challenge": challenge, "code_challenge_method": "S256", **override}
    s, h, b = call("GET", f"{PUB}/authorize?{urllib.parse.urlencode(q)}", headers={"X-Mock-Login": login} if login else {})
    return s, h, b, verifier, q


def query(location):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)


def redeem(location, verifier, auth=BASIC):
    return call("POST", f"{BACK}/token", {"grant_type": "authorization_code", "code": query(location)["code"][0],
                                          "redirect_uri": REDIRECT, "code_verifier": verifier}, auth, form=True)


call("POST", f"{HOOKS}/_test/reset")
s, _, d = call("GET", f"{BACK}/.well-known/openid-configuration")
ok(d["jwks_uri"] == f"{BACK}/jwks" and d["token_endpoint"] == f"{BACK}/token", "back-channel discovery points at the back channel")
key = jwt.PyJWK(call("GET", f"{BACK}/jwks")[2]["keys"][0]).key

s, h, _, verifier, q = authorize("romans@example.org")
ok(s == 302 and h["Location"].startswith(REDIRECT + "?") and query(h["Location"])["state"] == [q["state"]],
   "authorize redirects with a code and the state")
s, hdr, tok = redeem(h["Location"], verifier)
ok(s == 200 and "no-store" in hdr["Cache-Control"], "token: 200, no-store")
idt = jwt.decode(tok["id_token"], key, algorithms=["RS256"], audience="dir", issuer="https://idp.localtest.me")
ok(idt["sub"] == "110000000000000000001" and idt["nonce"] == q["nonce"] and idt["email_verified"] is True
   and idt["exp"] - idt["iat"] == 300, "id_token claims; an address picks its lowest sub")
s, _, ui = call("GET", f"{BACK}/userinfo", headers={"Authorization": f"Bearer {tok['access_token']}"})
ok(s == 200 and ui["sub"] == idt["sub"], "userinfo")
s, _, b = redeem(h["Location"], verifier)
ok(s == 400 and b["error"] == "invalid_grant", "a code works once")

_, h, _, verifier, _ = authorize("sub:110000000000000000008")
s, _, b = redeem(h["Location"], "wrong" * 10)
ok(s == 400 and b["error"] == "invalid_grant", "wrong PKCE verifier -> invalid_grant")
_, h, _, verifier, _ = authorize("sub:110000000000000000008")
s, _, b = redeem(h["Location"], verifier, {"Authorization": "Basic " + base64.b64encode(b"dir:nope").decode()})
ok(s == 401 and b["error"] == "invalid_client", "wrong client secret -> 401 invalid_client")

s, _, b, *_ = authorize(None)
ok(s == 400 and b["error"] == "login_required", "no X-Mock-Login -> 400 login_required")
ok(authorize("romans@example.org", redirect_uri="https://evil.example/cb")[0] == 400, "unregistered redirect_uri -> 400")
s, h, *_ = authorize("romans@example.org", code_challenge_method="plain")
ok(s == 302 and query(h["Location"])["error"] == ["invalid_request"], "plain PKCE -> error redirect")

call("POST", f"{HOOKS}/_test/accounts/110000000000000000009", {"email": "mia@new.example"})
_, h, _, verifier, _ = authorize("sub:110000000000000000009")
_, _, tok = redeem(h["Location"], verifier)
ok(jwt.decode(tok["id_token"], key, algorithms=["RS256"], audience="dir")["email"] == "mia@new.example",
   "a changed address shows in the next id_token")
call("POST", f"{HOOKS}/_test/reset")
ok(authorize("mia@new.example")[0] == 400, "reset restores the seed")
sys.exit(1 if failed else 0)

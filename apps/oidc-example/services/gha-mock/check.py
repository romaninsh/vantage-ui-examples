# Usage: docker compose exec -T gha-mock python - < services/gha-mock/check.py
"""gha-mock's public listener on egress (TLS discovery, JWKS, signatures), which the harness
can't reach. Runs inside the gha-mock container: its own network and the cluster CA."""

import json
import ssl
import sys
import urllib.request

import jwt

PUB = "https://gha-mock.egress:8443"
HOOKS = "http://gha-mock.hooks:8081"
CTX = ssl.create_default_context(cafile="/pki/ca.crt")
failed = 0


def call(method, url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, context=CTX if url.startswith("https") else None, timeout=5) as r:
        return json.loads(r.read())


def ok(cond, what):
    global failed
    failed += not cond
    print(("PASS " if cond else "FAIL ") + what)


d = call("GET", f"{PUB}/.well-known/openid-configuration")
ok(d["issuer"] == PUB and d["jwks_uri"] == f"{PUB}/.well-known/jwks"
   and d["id_token_signing_alg_values_supported"] == ["RS256"] and d["claims_supported"], "discovery over TLS")
jwks = call("GET", d["jwks_uri"])
ok(all(k.get("kid") and not {"d", "p", "q", "dp", "dq", "qi"} & k.keys() for k in jwks["keys"]), "jwks: public members and kid")
key = jwt.PyJWK(jwks["keys"][0]).key
t = call("POST", f"{HOOKS}/_test/tokens", {})["token"]
jwt.decode(t, key, algorithms=["RS256"], audience="https://dir.localtest.me", issuer=PUB)
ok(True, "run token verifies against the published key")
f = call("POST", f"{HOOKS}/_test/forge", {})["token"]
try:
    jwt.decode(f, key, algorithms=["RS256"], audience="https://dir.localtest.me")
    ok(False, "forged token fails the signature")
except jwt.InvalidSignatureError:
    ok(jwt.get_unverified_header(f)["kid"] == jwks["keys"][0]["kid"], "forged token: published kid, bad signature")
sys.exit(1 if failed else 0)

# Usage: docker compose exec -T kube-mock python - < services/kube-mock/check.py
"""kube-mock's API on kube-api (discovery, JWKS, TokenReview), which the harness can't reach.
Runs inside the kube-mock container: its own network, the cluster CA and dir's kube-token."""

import json
import ssl
import sys
import time
import urllib.error
import urllib.request

import jwt

HOOKS = "http://kube-mock.hooks:8081"
API = "https://kubernetes.default.svc.cluster.local:6443"
ISS = "https://kubernetes.default.svc.cluster.local"
CTX = ssl.create_default_context(cafile="/pki/ca.crt")
failed = 0


def call(method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, context=CTX if url.startswith("https") else None, timeout=5) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def read(ns, pod, name):
    with open(f"/projected/{ns}/{pod}/{name}") as f:
        return f.read().strip()


def review(token, audiences=("dir",), caller=None):
    caller = caller if caller is not None else read("dir", "dir-0", "kube-token")
    return call("POST", f"{API}/apis/authentication.k8s.io/v1/tokenreviews",
                {"apiVersion": "authentication.k8s.io/v1", "kind": "TokenReview",
                 "spec": {"token": token, "audiences": list(audiences)}},
                {"Authorization": f"Bearer {caller}"} if caller else {})


def authenticated(token, **kw):
    return review(token, **kw)[1]["status"]["authenticated"]


def ok(cond, what):
    global failed
    failed += not cond
    print(("PASS " if cond else "FAIL ") + what)


def mint(ns, **kw):
    body = {"namespace": ns, "service_account": ns, "pod": f"{ns}-0", "audience": "dir", "expiration_seconds": 600, **kw}
    return call("POST", f"{HOOKS}/_test/tokens", body)[1]["token"]


call("POST", f"{HOOKS}/_test/reset")
s, d = call("GET", f"{API}/.well-known/openid-configuration")
ok(s == 200 and d["issuer"] == ISS and d["jwks_uri"] == f"{API}/openid/v1/jwks", "discovery")
s, jwks = call("GET", f"{API}/openid/v1/jwks")
ok(all(k.get("kid") and not {"d", "p", "q", "dp", "dq", "qi"} & k.keys() for k in jwks["keys"]), "jwks: public members and kid")
key = jwt.PyJWK(jwks["keys"][0]).key
peak = read("peak", "peak-0", "dir-token")
c = jwt.decode(peak, key, algorithms=["RS256"], audience="dir", issuer=ISS)
ok(c["sub"] == "system:serviceaccount:peak:peak", "projected token verifies against the jwks")
c = jwt.decode(read("dir", "dir-0", "kube-token"), key, algorithms=["RS256"], audience=ISS)
ok(c["exp"] - c["iat"] == 3600, "dir's kube-token: API server audience, 3600 s")

s, r = review(peak)
st = r.get("status", {})
ok(s == 201 and st.get("authenticated") is True and st["user"]["username"] == "system:serviceaccount:peak:peak"
   and st["user"]["extra"]["authentication.kubernetes.io/pod-name"] == ["peak-0"]
   and st["audiences"] == ["dir"], "tokenreview: 201, user, pod extra, audiences")
ok(review(peak, caller="")[0] == 403, "no bearer -> 403")
ok(review(peak, caller=peak)[0] == 403, "caller token for another audience -> 403")
ok(review(peak, caller=mint("peak", audience=ISS))[0] == 403, "caller not in auth_delegator -> 403")
ok(authenticated(peak, audiences=["peak"]) is False, "wrong audience -> not authenticated")
forged = call("POST", f"{HOOKS}/_test/forge", {"namespace": "sales", "service_account": "sales",
                                                "pod": "sales-0", "audience": "dir"})[1]["token"]
ok(authenticated(forged) is False, "forged -> not authenticated")
ok(authenticated(mint("sales", iat=int(time.time()) - 3600)) is False, "expired -> not authenticated")

minted = mint("sales")
ok(authenticated(minted) is True, "minted token -> authenticated")
call("DELETE", f"{HOOKS}/_test/pods/sales/sales-0")
ok(authenticated(minted) is False, "deleted pod's token -> not authenticated")
call("POST", f"{HOOKS}/_test/pods/sales/sales-0")
ok(authenticated(minted) is False, "old token stays dead after recreate")
fresh = read("sales", "sales-0", "dir-token")
ok(authenticated(fresh) is True, "recreated pod's projected token -> authenticated")
call("POST", f"{HOOKS}/_test/reset")
ok(authenticated(minted) is False, "pre-deletion token stays dead after reset")
ok(authenticated(fresh) is False, "recreated pod's token dies when reset restores the seeded uid")
ok(authenticated(read("sales", "sales-0", "dir-token")) is True, "reset projects a working token")
sys.exit(1 if failed else 0)

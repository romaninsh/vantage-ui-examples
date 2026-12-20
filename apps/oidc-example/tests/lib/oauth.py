"""dir's internal endpoints, called the way a workload calls them: client_id plus the pod's
projected service-account token as an RFC 7523 client assertion."""

from __future__ import annotations

import base64
import hashlib
import secrets
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

import httpx

from . import env
from .browser import Browser

ASSERTION_TYPE = "urn:ietf:params:oauth:client-assertion-type:jwt-bearer"
TOKEN_EXCHANGE = "urn:ietf:params:oauth:grant-type:token-exchange"
ACCESS_TOKEN_TYPE = "urn:ietf:params:oauth:token-type:access_token"

def internal() -> httpx.Client:
    return env.internal_http()


def stolen(namespace: str) -> str:
    """The token the kubelet (kube-mock) projected into that namespace's pod."""
    with open(env.STOLEN.format(namespace=namespace)) as f:
        return f.read().strip()


def client_auth(client_id: str, assertion: str | None = None) -> dict[str, str]:
    return {
        "client_id": client_id,
        "client_assertion_type": ASSERTION_TYPE,
        "client_assertion": assertion if assertion is not None else stolen(client_id),
    }


def token(client_id: str, assertion: str | None = None, **form: str) -> httpx.Response:
    return internal().post(f"{env.DIR_INTERNAL}/token", data={**client_auth(client_id, assertion), **form})


def introspect(client_id: str, value: str, assertion: str | None = None) -> httpx.Response:
    return internal().post(f"{env.DIR_INTERNAL}/introspect", data={**client_auth(client_id, assertion), "token": value})


def active(client_id: str, value: str) -> dict:
    r = introspect(client_id, value)
    assert r.status_code == 200, r.text
    return r.json()


def revoke(client_id: str, value: str) -> httpx.Response:
    return internal().post(f"{env.DIR_INTERNAL}/revoke", data={**client_auth(client_id), "token": value})


def client_credentials(client_id: str, audience: str, scope: str, assertion: str | None = None) -> httpx.Response:
    return token(client_id, assertion, grant_type="client_credentials", audience=audience, scope=scope)


def exchange(client_id: str, subject_token: str, audience: str, scope: str) -> httpx.Response:
    return token(client_id, grant_type=TOKEN_EXCHANGE, subject_token=subject_token,
                 subject_token_type=ACCESS_TOKEN_TYPE, audience=audience, scope=scope)


def pkce() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


@dataclass
class Tokens:
    access_token: str
    refresh_token: str
    id_token: str
    browser: Browser


@dataclass
class Code:
    code: str
    verifier: str
    redirect_uri: str
    browser: Browser

    def redeem(self, client_id: str | None = None, verifier: str | None = None) -> httpx.Response:
        app = client_id or urlsplit(self.redirect_uri).hostname.split(".")[0]
        return token(app, grant_type="authorization_code", code=self.code,
                     redirect_uri=self.redirect_uri, code_verifier=verifier or self.verifier)


def code_for(app: str, who: str, browser: Browser | None = None) -> Code:
    """An authorization code for `app`, the harness playing the app: the authorization request
    is ours (our state, nonce and PKCE), and the browser stops at the app's callback.
    Pass the same browser twice to get a second code from the same dir SSO session."""
    browser = browser or Browser(person=env.PEOPLE[who][1])
    verifier, challenge = pkce()
    redirect_uri = f"{env.APP[app]}/callback"
    state, nonce = secrets.token_urlsafe(16), secrets.token_urlsafe(16)
    first = browser.get(f"{env.DIR}/authorize", params={
        "response_type": "code", "client_id": app, "redirect_uri": redirect_uri, "scope": "openid",
        "state": state, "nonce": nonce, "code_challenge": challenge, "code_challenge_method": "S256",
    })
    last = browser.follow(first, stop_at=redirect_uri)
    query = parse_qs(urlsplit(last.headers["location"]).query)
    assert query.get("state") == [state], query
    assert "code" in query, f"{who} got no code for {app}: {query}"
    return Code(query["code"][0], verifier, redirect_uri, browser)


def tokens_as(app: str, who: str) -> Tokens:
    """A person's tokens for `app`, got the way that app's pod gets them: a code redeemed with
    the app's stolen projected token. For the tests that need a real user token, which the
    apps never show the browser."""
    code = code_for(app, who)
    r = code.redeem()
    assert r.status_code == 200, r.text
    body = r.json()
    return Tokens(body["access_token"], body["refresh_token"], body["id_token"], code.browser)

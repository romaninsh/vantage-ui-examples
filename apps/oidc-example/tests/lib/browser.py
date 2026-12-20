"""A browser: one cookie jar, redirects followed one hop at a time so tests can see each one."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import parse_qs, urljoin, urlsplit

import httpx

from . import env


@dataclass
class Hop:
    status: int
    url: str
    location: str | None
    set_cookies: list[str] = field(default_factory=list)
    body: str = ""

    @property
    def host(self) -> str:
        return urlsplit(self.url).hostname or ""

    @property
    def query(self) -> dict[str, str]:
        return {k: v[0] for k, v in parse_qs(urlsplit(self.url).query).items()}


@dataclass
class Browser:
    http: httpx.Client = field(
        default_factory=lambda: httpx.Client(verify=env.CADDY_ROOT, follow_redirects=False, timeout=5)
    )
    hops: list[Hop] = field(default_factory=list)
    # Who is at the keyboard: sent to the provider only, as X-Mock-Login (services/idp-mock).
    person: str | None = None

    def get(self, url: str, **kw) -> httpx.Response:
        if self.person and urlsplit(url).hostname == urlsplit(env.IDP).hostname:
            kw["headers"] = {**kw.get("headers", {}), "X-Mock-Login": self.person}
        return self.http.get(url, **kw)

    def post(self, url: str, **kw) -> httpx.Response:
        return self.http.post(url, **kw)

    def follow(self, response: httpx.Response, stop_at: str | None = None, limit: int = 12) -> httpx.Response:
        """Follow redirects, recording every hop. With `stop_at`, return the redirect whose
        Location starts with it, without following it (to capture a code)."""
        for _ in range(limit):
            location = response.headers.get("location")
            self.hops.append(Hop(response.status_code, str(response.url), location,
                                 response.headers.get_list("set-cookie"), response.text))
            if not response.is_redirect:
                return response
            target = urljoin(str(response.url), location)
            if stop_at and target.startswith(stop_at):
                return response
            response = self.get(target)
        raise AssertionError(f"more than {limit} redirects: {[h.url for h in self.hops]}")

    def start_login(self, app: str, who: str | None = None, *, account: str | None = None,
                    return_to: str = "/api/me") -> httpx.Response:
        """Press the app's sign-in button as `who` (or as a provider account, `sub:<sub>`)."""
        self.hops.clear()
        self.person = account or env.PEOPLE[who][1]
        return self.get(f"{env.APP[app]}/login", params={"return_to": return_to})

    def sign_in(self, app: str, who: str | None = None, *, account: str | None = None,
                return_to: str = "/api/me") -> httpx.Response:
        """Start at the app's /login and follow through dir and the provider.
        Success ends on `return_to` with 200; a refusal ends on the app's 403 answer."""
        return self.follow(self.start_login(app, who, account=account, return_to=return_to))

    def confirm_logout(self, pending: httpx.Response) -> httpx.Response:
        """dir's logout confirmation is JSON; the frontend posts it back as JSON from dir's origin."""
        body = pending.json()["logout"]
        return self.post(f"{env.DIR}/logout", json=body, headers={"Origin": env.DIR})

    def sign_out(self, app: str) -> httpx.Response:
        """The app's sign-out, then dir's confirmation, ending on the app's signed-out page."""
        self.hops.clear()
        to_dir = self.follow(self.post(f"{env.APP[app]}/logout", headers={"Origin": env.APP[app]}))
        if to_dir.status_code == 200 and urlsplit(str(to_dir.url)).hostname == urlsplit(env.DIR).hostname:
            return self.follow(self.confirm_logout(to_dir))
        return to_dir

    def api(self, app: str, path: str) -> httpx.Response:
        return self.get(f"{env.APP[app]}{path}")

    def hosts(self) -> list[str]:
        return [h.host for h in self.hops]

    def has_cookie(self, name: str) -> bool:
        return any(c.name == name for c in self.http.cookies.jar)

    def set_cookies(self) -> list[tuple[str, str]]:
        """(host, raw Set-Cookie header) for every cookie set along the recorded hops."""
        return [(h.host, raw) for h in self.hops for raw in h.set_cookies]


def signed_in(app: str, who: str) -> Browser:
    browser = Browser()
    final = browser.sign_in(app, who)
    assert final.status_code == 200, f"{who} couldn't sign in to {app}: {final.status_code} {final.text[:200]}"
    return browser

"""The cluster from outside: network probes, stopping and starting services, the mocks' and
peak's test hooks, and dir's admin API."""

from __future__ import annotations

import time
from contextlib import contextmanager

import docker
import httpx

from . import env
from .browser import Browser, signed_in

_docker = docker.from_env()


def container(service: str):
    return _docker.containers.get(f"{env.PROJECT}-{service}-1")


def addresses(service: str) -> list[str]:
    """Every IP the service's container has, on every network it's on."""
    networks = container(service).attrs["NetworkSettings"]["Networks"]
    return [n["IPAddress"] for n in networks.values() if n.get("IPAddress")]


def _curl(probe: str, url: str) -> int:
    code, _ = container(probe).exec_run(
        ["curl", "-sk", "-o", "/dev/null", "--connect-timeout", "2", "-m", "3", url]
    )
    return code


def reachable(probe: str, host: str, port: int) -> bool:
    """Whether the probe (which shares a service's network stack) opens a TCP connection to
    host:port by name. TLS and HTTP don't matter: curl's exit codes 6 (no such name),
    7 (refused or no route) and 28 (timeout) mean unreachable; anything else got a connection."""
    return _curl(probe, f"https://{host}:{port}/") not in (6, 7, 28)


def unreachable_by_address(probe: str, service: str, port: int) -> bool:
    """The stronger denial: even knowing every address of the service, the probe connects to
    none of them on that port. Name lookup plays no part, so a typo can't make this pass."""
    ips = addresses(service)
    assert ips, f"{service} has no address: is it running?"
    return all(_curl(probe, f"https://{ip}:{port}/") in (7, 28) for ip in ips)


@contextmanager
def stopped(service: str, health: str | None = None):
    """Stop a service for the length of the block, then start it and wait until it's healthy.
    Everything sharing its network stack (its TLS sidecar, its probe, a dev egress proxy) is
    restarted too: a restarted container gets a new one, and theirs would be left without."""
    c = container(service)
    c.stop(timeout=2)
    try:
        yield
    finally:
        c.start()
        sharing = _docker.containers.list(filters={"label": f"com.docker.compose.project={env.PROJECT}"})
        for other in sharing:
            if other.attrs["HostConfig"]["NetworkMode"] == f"container:{c.id}":
                other.restart(timeout=1)
        if health:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                try:
                    if httpx.get(health, verify=env.CADDY_ROOT, timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(0.2)
            else:
                raise AssertionError(f"{service} didn't come back")


idp_hooks = httpx.Client(base_url=env.IDP_TEST, timeout=5)
peak_hooks = httpx.Client(base_url=env.PEAK_TEST, timeout=5)


def idp_set_account(sub: str, **fields) -> None:
    idp_hooks.post(f"/_test/accounts/{sub}", json=fields).raise_for_status()


def idp_reset() -> None:
    idp_hooks.post("/_test/reset").raise_for_status()


@contextmanager
def peak_lead(lead_id: str, visits: int = 1, pages: int = 1):
    """A lead that exists in peak's own database for the length of the block."""
    peak_hooks.post("/_test/leads", json={"id": lead_id, "visits": visits, "pages": pages}).raise_for_status()
    try:
        yield
    finally:
        peak_hooks.delete(f"/_test/leads/{lead_id}").raise_for_status()


def peak_sessions_idle(seconds: int) -> None:
    peak_hooks.post("/_test/sessions/idle", json={"seconds": seconds}).raise_for_status()


class DirAdmin:
    """Romans, signed in to dir's admin API through his dir SSO session."""

    def __init__(self) -> None:
        self.browser: Browser = signed_in("peak", "romans")   # leaves the dir SSO cookie in the jar
        self.headers = {"Origin": env.DIR}

    def _put(self, path: str, body: dict) -> None:
        r = self.browser.http.put(f"{env.DIR}{path}", json=body, headers=self.headers)
        assert r.status_code in (200, 204), r.text

    def set_role(self, person: str, app: str, role: str) -> None:
        self._put(f"/admin/roles/{person}/{app}", {"role": role})

    def remove_role(self, person: str, app: str) -> None:
        r = self.browser.http.delete(f"{env.DIR}/admin/roles/{person}/{app}", headers=self.headers)
        assert r.status_code in (200, 204), r.text

    def set_rule(self, rule_id: str, enabled: bool) -> None:
        self._put(f"/admin/federation-rules/{rule_id}", {"enabled": enabled})

    def set_delegation(self, grant_id: str, enabled: bool) -> None:
        self._put(f"/admin/delegation-grants/{grant_id}", {"enabled": enabled})

    def set_active(self, who: str, active: bool) -> None:
        self._put(f"/admin/people/{env.PEOPLE[who][0]}", {"active": active})

    @contextmanager
    def rule_disabled(self, rule_id: str):
        self.set_rule(rule_id, False)
        try:
            yield
        finally:
            self.set_rule(rule_id, True)

    @contextmanager
    def delegation_disabled(self, grant_id: str):
        self.set_delegation(grant_id, False)
        try:
            yield
        finally:
            self.set_delegation(grant_id, True)

    @contextmanager
    def switched_off(self, who: str):
        self.set_active(who, False)
        try:
            yield
        finally:
            self.set_active(who, True)

    @contextmanager
    def without_role(self, who: str, app: str, restore: str):
        person = env.PEOPLE[who][0]
        self.remove_role(person, app)
        try:
            yield
        finally:
            self.set_role(person, app, restore)

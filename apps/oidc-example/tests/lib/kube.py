"""kube-mock's test hooks: mint and forge service-account tokens, delete and recreate pods."""

from __future__ import annotations

import httpx
import jwt

from . import env

hooks = httpx.Client(base_url=env.KUBE_TEST, timeout=5)


def mint(namespace: str, service_account: str | None = None, pod: str | None = None,
         audience: str = "dir", expiration_seconds: int = 600, iat: int | None = None) -> str:
    body = {
        "namespace": namespace,
        "service_account": service_account or namespace,
        "pod": pod or f"{namespace}-0",
        "audience": audience,
        "expiration_seconds": expiration_seconds,
    }
    if iat is not None:
        body["iat"] = iat
    r = hooks.post("/_test/tokens", json=body)
    r.raise_for_status()
    return r.json()["token"]


def forge(namespace: str, audience: str = "dir") -> str:
    r = hooks.post("/_test/forge", json={"namespace": namespace, "service_account": namespace,
                                         "pod": f"{namespace}-0", "audience": audience})
    r.raise_for_status()
    return r.json()["token"]


def delete_pod(namespace: str, name: str) -> None:
    hooks.delete(f"/_test/pods/{namespace}/{name}").raise_for_status()


def recreate_pod(namespace: str, name: str) -> None:
    hooks.post(f"/_test/pods/{namespace}/{name}").raise_for_status()


def rotate(namespace: str, name: str) -> None:
    hooks.post(f"/_test/rotate/{namespace}/{name}").raise_for_status()


def reset() -> None:
    hooks.post("/_test/reset").raise_for_status()


def claims(token: str) -> dict:
    """Read a projected token's claims without verifying (the tests check the format, dir verifies)."""
    return jwt.decode(token, options={"verify_signature": False})

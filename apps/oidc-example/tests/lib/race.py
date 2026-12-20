"""The same request, several times at once: single-use things (codes, refresh tokens, GitHub
token ids) must stay single-use when the uses arrive together, not only one after another."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

import httpx

AT_ONCE = 8


def at_once(send: Callable[[], httpx.Response], n: int = AT_ONCE) -> list[httpx.Response]:
    """Call `send` from `n` threads released together, and return every answer."""
    start = threading.Barrier(n)

    def one() -> httpx.Response:
        start.wait()
        return send()

    with ThreadPoolExecutor(max_workers=n) as pool:
        return list(pool.map(lambda _: one(), range(n)))


def won(answers: list[httpx.Response]) -> list[httpx.Response]:
    """The answers that got something (200), after checking every other one was a plain refusal."""
    winners = [r for r in answers if r.status_code == 200]
    for r in answers:
        if r.status_code != 200:
            assert r.status_code == 400 and r.json()["error"] == "invalid_grant", r.text
    return winners

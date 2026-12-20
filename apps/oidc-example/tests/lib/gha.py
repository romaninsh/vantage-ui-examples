"""The lead ingestor: a GitHub Actions run, played by the harness. gha-mock gives it the OIDC
token such a run would get; dir's public /federation/token trades that for a peak token."""

from __future__ import annotations

import time
import uuid

import httpx

from . import env

hooks = httpx.Client(base_url=env.GHA_TEST, timeout=5)

ISSUER = "https://gha-mock.egress:8443"
AUDIENCE = env.DIR

# The run the federation rule admits (seeds/dir/seed.sql, gha-lead-feeds).
GOOD = {
    "sub": "repo:acme/lead-feeds:environment:lead-ingest", "environment": "lead-ingest",
    "repository": "acme/lead-feeds", "repository_id": "880001",
    "repository_owner": "acme", "repository_owner_id": "770001",
    "ref": "refs/heads/main", "ref_type": "branch",
    "workflow_ref": "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/main",
    "job_workflow_ref": "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/main",
    "event_name": "schedule", "runner_environment": "github-hosted",
}


def run_token(**changes) -> str:
    """The token a workflow run gets: GOOD with `changes` applied (None removes a claim)."""
    claims = {"aud": AUDIENCE, "jti": str(uuid.uuid4()), **GOOD, **changes}
    r = hooks.post("/_test/tokens", json={"claims": claims})
    r.raise_for_status()
    return r.json()["token"]


def forged_token() -> str:
    r = hooks.post("/_test/forge", json={"claims": {"aud": AUDIENCE, **GOOD}})
    r.raise_for_status()
    return r.json()["token"]


def federate(subject_token: str, audience: str = "peak", scope: str = "leads:add",
             token_type: str = "urn:ietf:params:oauth:token-type:jwt") -> httpx.Response:
    return env.public_http().post(f"{env.DIR}/federation/token", data={
        "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
        "subject_token": subject_token, "subject_token_type": token_type,
        "audience": audience, "scope": scope,
    })


def ingestor_token() -> str:
    r = federate(run_token())
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def add(bearer: str | None, body: dict | None = None) -> httpx.Response:
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    return env.public_http().post(f"{env.APP['peak']}/add", headers=headers,
                                  json=body if body is not None else {"external_ref": "feed-1", "visits": 1, "pages": 1})


def an_hour_ago() -> int:
    return int(time.time()) - 3600

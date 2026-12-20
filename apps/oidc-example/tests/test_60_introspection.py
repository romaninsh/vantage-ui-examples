"""Introspection (RFC 7662) and peak's internal API: only the token's audience learns anything,
and sales lists peak's ids as itself (rule 5; DESIGN.md 2.2, 2.3, 10.15-17)."""

from __future__ import annotations

import httpx

from lib import env, oauth


def peak_leads(bearer: str | None) -> httpx.Response:
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    return env.internal_http().get(f"{env.INTERNAL['peak']}/internal/leads", headers=headers)


def test_introspection_needs_an_authenticated_caller():
    value = oauth.tokens_as("sales", "peter").access_token
    r = oauth.internal().post(f"{env.DIR_INTERNAL}/introspect", data={"token": value})
    assert r.status_code == 401


def test_only_the_audience_learns_about_a_token():
    value = oauth.tokens_as("sales", "peter").access_token
    assert oauth.active("sales", value)["active"] is True
    assert oauth.active("peak", value) == {"active": False}


def test_introspection_returns_the_roles_in_the_callers_app_now():
    info = oauth.active("peak", oauth.tokens_as("peak", "denis").access_token)
    assert info["sub"] == "p-denis" and info["roles"] == ["viewer"]
    assert "email" not in info, "introspection tells the app what it needs, no more"


def test_an_unknown_token_is_simply_inactive():
    assert oauth.active("sales", "x" * 43) == {"active": False}


def test_sales_lists_peak_ids_as_itself():
    bearer = oauth.client_credentials("sales", "peak", "leads:read").json()["access_token"]
    r = peak_leads(bearer)
    assert r.status_code == 200
    assert sorted(r.json()["lead_ids"]) == env.PEAK_LEADS
    assert set(r.json()) == {"lead_ids"}


def test_peak_internal_refuses_everything_else():
    assert peak_leads(None).status_code == 401
    assert peak_leads("not-a-token").status_code == 401
    # A person's peak token: right audience, but it has a subject, and the API is for sales only.
    assert peak_leads(oauth.tokens_as("peak", "peter").access_token).status_code == 403
    # A person's sales token: the wrong audience, so it's inactive to peak.
    assert peak_leads(oauth.tokens_as("sales", "peter").access_token).status_code == 401


def test_a_revoked_client_credentials_token_stops_at_once():
    bearer = oauth.client_credentials("sales", "peak", "leads:read").json()["access_token"]
    assert oauth.revoke("sales", bearer).status_code == 200
    assert peak_leads(bearer).status_code == 401


def test_only_access_tokens_are_introspectable():
    """A refresh token or an authorization code says nothing at the introspection endpoint."""
    tokens = oauth.tokens_as("sales", "peter")
    assert oauth.active("sales", tokens.refresh_token) == {"active": False}
    assert oauth.active("sales", oauth.code_for("sales", "peter").code) == {"active": False}

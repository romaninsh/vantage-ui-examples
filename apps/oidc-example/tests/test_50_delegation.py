"""peak asking sales on a viewer's behalf: RFC 8693 token exchange at dir, gated by a delegation
grant (rule 6; DESIGN.md D6, section 5, 10.14-18)."""

import time

import httpx
import pytest

from lib import env, oauth
from lib.cluster import DirAdmin


def contacts(bearer: str, lead_ids=env.PEAK_LEADS) -> httpx.Response:
    return env.internal_http().post(f"{env.INTERNAL['sales']}/internal/contacts",
                               json={"lead_ids": lead_ids}, headers={"Authorization": f"Bearer {bearer}"})


def exchanged_for(who: str, scope: str = "contacts:read") -> str:
    peak = oauth.tokens_as("peak", who)
    r = oauth.exchange("peak", peak.access_token, "sales", scope)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["issued_token_type"] == "urn:ietf:params:oauth:token-type:access_token"
    assert body["expires_in"] <= 60
    return body["access_token"]


def test_the_exchanged_token_names_the_viewer_and_the_acting_app():
    info = oauth.active("sales", exchanged_for("peter"))
    assert info["active"] is True
    assert info["sub"] == "p-peter" and info["aud"] in ("sales", ["sales"])
    assert info["act"] == {"client_id": "peak"}
    assert info["scope"] == "contacts:read"
    assert info["exp"] - time.time() <= 60
    assert info["roles"] == ["salesperson"], "roles in sales, the caller's app"


def test_sales_answers_for_the_viewer_not_for_peak():
    r = contacts(exchanged_for("peter"))
    assert r.status_code == 200
    by_id = {lead["id"]: lead for lead in r.json()["leads"]}
    assert by_id["L-1003"]["status"] == "mine" and "name" in by_id["L-1003"]
    assert by_id["L-1001"] == {"id": "L-1001", "status": "claimed_by_other"}
    assert not [i for i in by_id if i.startswith("E-")]


def test_naming_someone_elses_leads_gets_nothing_more():
    r = contacts(exchanged_for("peter"), lead_ids=["L-1001", "L-1002", "E-2001"])
    statuses = {lead["id"]: lead["status"] for lead in r.json()["leads"]}
    assert statuses == {"L-1001": "claimed_by_other", "L-1002": "claimed_by_other"}


def test_peak_can_exchange_only_tokens_issued_to_peak():
    sales_token = oauth.tokens_as("sales", "peter").access_token
    r = oauth.exchange("peak", sales_token, "sales", "contacts:read")
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_sales_has_no_grant_to_act_for_anyone_toward_peak():
    sales_token = oauth.tokens_as("sales", "peter").access_token
    r = oauth.exchange("sales", sales_token, "peak", "leads:read")
    assert r.status_code == 400 and r.json()["error"] == "unauthorized_client"


@pytest.mark.parametrize("audience,scope,error", [
    ("sales", "contacts:write", "invalid_scope"),
    ("dir", "contacts:read", "invalid_target"),
])
def test_the_exchange_stays_inside_the_grant(audience, scope, error):
    peak = oauth.tokens_as("peak", "peter")
    r = oauth.exchange("peak", peak.access_token, audience, scope)
    assert r.status_code == 400 and r.json()["error"] == error


def test_an_exchanged_token_cant_be_exchanged_again():
    r = oauth.exchange("peak", exchanged_for("peter"), "sales", "contacts:read")
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_revoking_the_viewers_token_kills_the_exchanged_one():
    peak = oauth.tokens_as("peak", "peter")
    delegated = oauth.exchange("peak", peak.access_token, "sales", "contacts:read").json()["access_token"]
    assert oauth.revoke("peak", peak.access_token).status_code == 200
    assert oauth.active("sales", delegated)["active"] is False
    assert contacts(delegated).status_code == 401


@pytest.mark.parametrize("token_for,expect", [
    (lambda: oauth.tokens_as("sales", "peter").access_token, 403),          # a person's own sales token: no act
    (lambda: oauth.tokens_as("peak", "peter").access_token, 401),           # aud=peak: inactive to sales
    (lambda: oauth.client_credentials("sales", "peak", "leads:read").json()["access_token"], 401),
    (lambda: "not-a-token", 401),
])
def test_contacts_accepts_only_delegated_tokens(token_for, expect):
    assert contacts(token_for()).status_code == expect


def test_contacts_without_a_token_challenges_for_bearer():
    r = env.internal_http().post(f"{env.INTERNAL['sales']}/internal/contacts", json={"lead_ids": env.PEAK_LEADS})
    assert r.status_code == 401
    assert r.headers["www-authenticate"].lower().startswith("bearer")


@pytest.mark.mutates
def test_a_viewer_who_lost_their_peak_role_cant_be_exchanged(dir_admin: DirAdmin):
    peak = oauth.tokens_as("peak", "peter")
    with dir_admin.without_role("peter", "peak", restore="viewer"):
        r = oauth.exchange("peak", peak.access_token, "sales", "contacts:read")
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


@pytest.mark.mutates
def test_disabling_the_delegation_grant_stops_exchanges_and_kills_exchanged_tokens(dir_admin: DirAdmin):
    live = exchanged_for("peter")
    with dir_admin.delegation_disabled("peak-sales-contacts"):
        assert oauth.active("sales", live) == {"active": False}
        assert contacts(live).status_code == 401
        peak = oauth.tokens_as("peak", "peter")
        r = oauth.exchange("peak", peak.access_token, "sales", "contacts:read")
        assert r.status_code == 400 and r.json()["error"] == "unauthorized_client"
    assert contacts(exchanged_for("peter")).status_code == 200

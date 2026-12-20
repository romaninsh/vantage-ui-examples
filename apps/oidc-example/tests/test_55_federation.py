"""The lead ingestor: a GitHub Actions run outside the cluster, admitted by its OIDC token
through dir's federation rule, allowed to add a lead and nothing else
(DESIGN.md D8, section 11, 10.21-26)."""

import time

import pytest

from lib import env, gha, oauth
from lib.race import at_once, won


def test_the_ingest_workflow_adds_a_lead():
    r = gha.federate(gha.run_token())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["issued_token_type"] == "urn:ietf:params:oauth:token-type:access_token"
    assert body["token_type"].lower() == "bearer"
    assert body["expires_in"] <= 300
    assert body["scope"] == "leads:add"
    assert "refresh_token" not in body
    assert body["access_token"].count(".") != 2, "opaque, not a JWT"
    added = gha.add(body["access_token"])
    assert added.status_code == 202
    assert added.json() == {"status": "added"}, "no id, no count, nothing about other leads"


def test_adding_stores_nothing(session):
    gha.add(gha.ingestor_token())
    ids = [lead["id"] for lead in session("peak", "romans").api("peak", "/api/leads").json()["leads"]]
    assert ids == env.PEAK_LEADS


def test_the_token_names_the_ingestor_and_no_person():
    info = oauth.active("peak", gha.ingestor_token())
    assert info["active"] is True
    assert info["client_id"] == "ingestor" and info["scope"] == "leads:add"
    assert "sub" not in info and "act" not in info


@pytest.mark.parametrize("changes,why", [
    ({"repository": "mallory/lead-feeds", "repository_id": "990001", "repository_owner_id": "990000"}, "another repository"),
    ({"repository_id": "880999"}, "same name, recreated repository"),
    ({"repository_owner_id": "770999"}, "same name, another owner"),
    ({"ref": "refs/heads/feature", "workflow_ref": "acme/lead-feeds/.github/workflows/ingest.yaml@refs/heads/feature"}, "another branch"),
    ({"ref": "refs/pull/7/merge", "event_name": "pull_request"}, "a pull request"),
    ({"workflow_ref": "acme/lead-feeds/.github/workflows/other.yaml@refs/heads/main"}, "another workflow file"),
    ({"event_name": "push"}, "an event the rule doesn't allow"),
    ({"runner_environment": "self-hosted"}, "a self-hosted runner"),
    ({"environment": "staging", "sub": "repo:acme/lead-feeds:environment:staging"}, "another environment"),
    ({"environment": None, "sub": "repo:acme/lead-feeds:ref:refs/heads/main"}, "no environment"),
    ({"job_workflow_ref": "mallory/tools/.github/workflows/steal.yaml@refs/heads/main"}, "a reusable workflow from elsewhere"),
    ({"repository_id": None}, "a missing claim"),
    ({"aud": "https://sales.localtest.me"}, "issued for another audience"),
    ({"iat": gha.an_hour_ago(), "nbf": gha.an_hour_ago(), "exp": gha.an_hour_ago() + 300}, "expired"),
    ({"iat": int(time.time()) - 900, "exp": int(time.time()) + 300}, "older than the rule's max age"),
    ({"iss": "https://token.actions.githubusercontent.com"}, "an issuer dir has no rule for"),
])
def test_dir_refuses_any_other_run(changes, why):
    r = gha.federate(gha.run_token(**changes))
    assert r.status_code == 400, why
    assert r.json()["error"] == "invalid_grant", why


def test_a_forged_token_is_refused():
    r = gha.federate(gha.forged_token())
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_a_github_token_works_once():
    token = gha.run_token()
    assert gha.federate(token).status_code == 200
    again = gha.federate(token)
    assert again.status_code == 400 and again.json()["error"] == "invalid_grant"


def test_a_github_token_sent_several_times_at_once_still_works_once():
    """The jti check must hold when the copies arrive together."""
    token = gha.run_token()
    winners = won(at_once(lambda: gha.federate(token)))
    assert len(winners) == 1, f"{len(winners)} exchanges of one GitHub token succeeded"


@pytest.mark.parametrize("audience,scope,error", [
    ("peak", "leads:read", "invalid_scope"),
    ("sales", "leads:add", "invalid_target"),
    ("dir", "leads:add", "invalid_target"),
])
def test_the_ingestor_gets_only_its_grant(audience, scope, error):
    r = gha.federate(gha.run_token(), audience=audience, scope=scope)
    assert r.status_code == 400 and r.json()["error"] == error


def test_other_tokens_cant_be_federated():
    for subject in (oauth.stolen("sales"), oauth.tokens_as("peak", "peter").access_token):
        r = gha.federate(subject)
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_the_public_federation_endpoint_issues_nothing_else():
    r = env.public_http().post(f"{env.DIR}/federation/token", data={
        "grant_type": "client_credentials", "audience": "peak", "scope": "leads:add"})
    assert r.status_code == 400 and r.json()["error"] == "unsupported_grant_type"


def test_the_ingestor_token_opens_nothing_else():
    bearer = gha.ingestor_token()
    auth = {"Authorization": f"Bearer {bearer}"}
    # peak's lists: the internal one (scope) and the browser API (sessions only).
    assert env.internal_http().get(f"{env.INTERNAL['peak']}/internal/leads", headers=auth).status_code == 403
    assert env.public_http().get(f"{env.APP['peak']}/api/leads", headers=auth).status_code == 401
    # sales: the wrong audience, so inactive there.
    assert env.internal_http().post(f"{env.INTERNAL['sales']}/internal/contacts",
                                    json={"lead_ids": env.PEAK_LEADS}, headers=auth).status_code == 401
    assert oauth.active("sales", bearer) == {"active": False}
    # It can't be exchanged for anything by an app either.
    r = oauth.exchange("peak", bearer, "sales", "contacts:read")
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


@pytest.mark.parametrize("bearer,expect", [
    (None, 401),
    (lambda: "not-a-token", 401),
    (lambda: oauth.tokens_as("peak", "romans").access_token, 403),        # even the admin's own token
    (lambda: oauth.client_credentials("sales", "peak", "leads:read").json()["access_token"], 403),
])
def test_add_accepts_only_the_ingestor(bearer, expect):
    r = gha.add(bearer() if callable(bearer) else bearer)
    assert r.status_code == expect
    if expect == 401:
        assert r.headers["www-authenticate"].lower().startswith("bearer")


def test_add_ignores_a_session_cookie(session):
    browser = session("peak", "romans")
    r = browser.post(f"{env.APP['peak']}/add", json={"external_ref": "x", "visits": 1, "pages": 1},
                     headers={"Origin": env.APP["peak"]})
    assert r.status_code == 401


@pytest.mark.parametrize("body", [{}, {"external_ref": "", "visits": 1, "pages": 1},
                                  {"external_ref": "x" * 129, "visits": 1, "pages": 1},
                                  {"external_ref": "x", "visits": 0, "pages": 1}])
def test_add_validates_its_body(body):
    assert gha.add(gha.ingestor_token(), body).status_code == 422


@pytest.mark.mutates
def test_disabling_the_rule_stops_the_ingestor_at_once(dir_admin):
    live = gha.ingestor_token()
    with dir_admin.rule_disabled("gha-lead-feeds"):
        assert gha.add(live).status_code == 401
        r = gha.federate(gha.run_token())
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"
    assert gha.add(gha.ingestor_token()).status_code == 202

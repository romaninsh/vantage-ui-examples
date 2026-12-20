"""Access changes in dir take effect on the next request: no app keeps a decision
(rule 8; DESIGN.md D3, section 8, 10.11-13)."""

import pytest

from lib import cluster, env, oauth
from lib.race import at_once, won
from lib.browser import Browser

pytestmark = pytest.mark.mutates


def test_removing_a_peak_role_stops_the_open_session_and_restoring_it_resumes(session, dir_admin):
    browser = session("peak", "peter")
    assert browser.api("peak", "/api/leads").status_code == 200
    with dir_admin.without_role("peter", "peak", restore="viewer"):
        assert browser.api("peak", "/api/leads").status_code == 403
    assert browser.api("peak", "/api/leads").status_code == 200, "no new sign-in needed"


def test_removing_a_sales_role_stops_sales_and_peaks_contacts(session, dir_admin):
    in_sales, in_peak = session("sales", "peter"), session("peak", "peter")
    with dir_admin.without_role("peter", "sales", restore="salesperson"):
        assert in_sales.api("sales", "/api/leads").status_code == 403
        assert in_peak.api("peak", "/api/leads").json()["sales_view"] == "unavailable"
    assert in_sales.api("sales", "/api/leads").status_code == 200
    assert in_peak.api("peak", "/api/leads").json()["sales_view"] == "available"


def test_a_role_change_shows_in_the_next_answer(session, dir_admin):
    browser = session("sales", "peter")
    dir_admin.set_role("p-peter", "sales", "admin")
    try:
        seen = {lead["id"]: lead for lead in browser.api("sales", "/api/leads").json()["leads"]}
        assert seen["L-1001"]["status"] == "claimed", "admin view, without signing in again"
    finally:
        dir_admin.set_role("p-peter", "sales", "salesperson")


def test_refresh_rotates_and_a_reused_refresh_token_kills_the_family():
    first = oauth.tokens_as("peak", "peter")
    r = oauth.token("peak", grant_type="refresh_token", refresh_token=first.refresh_token)
    assert r.status_code == 200
    second = r.json()
    assert second["refresh_token"] != first.refresh_token
    reuse = oauth.token("peak", grant_type="refresh_token", refresh_token=first.refresh_token)
    assert reuse.status_code == 400 and reuse.json()["error"] == "invalid_grant"
    assert oauth.active("peak", second["access_token"])["active"] is False


def test_refresh_rechecks_rule_1(dir_admin):
    tokens = oauth.tokens_as("peak", "peter")
    with dir_admin.without_role("peter", "peak", restore="viewer"):
        r = oauth.token("peak", grant_type="refresh_token", refresh_token=tokens.refresh_token)
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_a_code_is_refused_when_rule_1_no_longer_holds(dir_admin):
    """Rule 1 is checked again when the code is redeemed, not only when it was issued."""
    code = oauth.code_for("peak", "peter")
    with dir_admin.without_role("peter", "peak", restore="viewer"):
        r = code.redeem()
        assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_a_refresh_token_spent_several_times_at_once_still_works_once():
    """Rotation must hold under concurrency: one new pair at most, and because the old refresh
    token was spent again, the whole family is revoked."""
    first = oauth.tokens_as("peak", "peter")
    winners = won(at_once(lambda: oauth.token("peak", grant_type="refresh_token",
                                              refresh_token=first.refresh_token)))
    assert len(winners) == 1, f"{len(winners)} rotations of one refresh token succeeded"
    assert oauth.active("peak", winners[0].json()["access_token"])["active"] is False


def test_only_a_dir_admin_changes_access(session):
    peter = session("peak", "peter")   # Peter's dir SSO session is in this jar
    r = peter.http.delete(f"{env.DIR}/admin/roles/p-denis/peak", headers={"Origin": env.DIR})
    assert r.status_code == 403


def test_admin_changes_need_dirs_origin(dir_admin):
    r = dir_admin.browser.http.delete(f"{env.DIR}/admin/roles/p-denis/peak",
                                      headers={"Origin": env.APP["peak"]})
    assert r.status_code == 403
    r = dir_admin.browser.http.delete(f"{env.DIR}/admin/roles/p-denis/peak")
    assert r.status_code == 403


def test_switching_a_person_off_ends_their_open_sessions(session, dir_admin):
    in_peak, in_sales = session("peak", "peter"), session("sales", "peter")
    with dir_admin.switched_off("peter"):
        assert in_peak.api("peak", "/api/leads").status_code == 401
        assert in_sales.api("sales", "/api/leads").status_code == 401
        assert Browser().sign_in("sales", "peter").status_code == 403
    # The sessions are gone, not paused: switching him back on needs a new sign-in.
    assert in_peak.api("peak", "/api/me").status_code == 401
    assert session("peak", "peter").api("peak", "/api/leads").status_code == 200


def test_an_idle_session_ends(session):
    browser = session("peak", "peter")
    cluster.peak_sessions_idle(901)          # SESSION_IDLE_SECONDS is 900 in compose.yaml
    assert browser.api("peak", "/api/me").status_code == 401
    assert browser.api("peak", "/api/me").status_code == 401, "the row is gone, not just refused once"


def test_a_new_peak_lead_shows_everywhere_on_the_next_request(session):
    """No component keeps a copy of peak's list: a lead added to peak's own database is in
    both views at once, and gone at once when it's removed."""
    in_peak, in_sales = session("peak", "peter"), session("sales", "peter")
    ids = lambda browser, app: {lead["id"] for lead in browser.api(app, "/api/leads").json()["leads"]}
    with cluster.peak_lead("L-1006"):
        assert "L-1006" in ids(in_peak, "peak")
        assert "L-1006" in ids(in_sales, "sales")
        by_id = {lead["id"]: lead for lead in in_sales.api("sales", "/api/leads").json()["leads"]}
        assert by_id["L-1006"]["status"] == "unclaimed"
    assert "L-1006" not in ids(in_peak, "peak")
    assert "L-1006" not in ids(in_sales, "sales")

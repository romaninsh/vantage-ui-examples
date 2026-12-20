"""Nothing is served from a copy: when a component is down, its data is missing, not stale
(rule 8; DESIGN.md section 8, 10.20)."""

import pytest

from lib import env
from lib.cluster import stopped

pytestmark = pytest.mark.mutates


def test_without_dir_both_apps_fail_closed(session):
    in_peak, in_sales = session("peak", "peter"), session("sales", "peter")
    with stopped("dir", health=f"{env.DIR}/healthz"):
        for browser, app in ((in_peak, "peak"), (in_sales, "sales")):
            r = browser.api(app, "/api/leads")
            assert r.status_code == 503
            assert "L-100" not in r.text
    assert in_peak.api("peak", "/api/leads").status_code == 200, "sessions survive a dir restart"


def test_without_sales_peak_shows_ids_and_says_why(session):
    browser = session("peak", "peter")
    with stopped("sales", health=f"{env.APP['sales']}/healthz"):
        body = browser.api("peak", "/api/leads").json()
        assert body["sales_view"] == "error"
        assert [lead["id"] for lead in body["leads"]] == env.PEAK_LEADS
        assert all(lead["sales"] is None for lead in body["leads"])


def test_without_peak_sales_has_no_lead_list(session):
    browser = session("sales", "peter")
    with stopped("peak", health=f"{env.APP['peak']}/healthz"):
        r = browser.api("sales", "/api/leads")
        assert r.status_code == 503
        assert "Ingrid" not in r.text

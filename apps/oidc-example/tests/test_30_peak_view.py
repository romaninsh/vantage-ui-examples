"""What peak viewers see: lead ids, with contacts from sales only where the viewer may see them
(rules 2 and 6; DESIGN.md 6b, 10.6-10)."""

import pytest

from lib import env


def leads(browser):
    r = browser.api("peak", "/api/leads")
    assert r.status_code == 200, r.text
    assert "no-store" in r.headers["cache-control"]
    return r.json()


@pytest.mark.parametrize("who,with_contacts", [
    ("peter", {"L-1003"}),
    ("denis", {"L-1001", "L-1002"}),
    ("romans", {"L-1001", "L-1002", "L-1003"}),
])
def test_viewers_see_contacts_only_for_what_they_may_see_in_sales(session, who, with_contacts):
    body = leads(session("peak", who))
    assert body["sales_view"] == "available"
    assert [lead["id"] for lead in body["leads"]] == env.PEAK_LEADS
    shown = {lead["id"] for lead in body["leads"] if "name" in (lead["sales"] or {})}
    assert shown == with_contacts


def test_what_peak_shows_for_someone_elses_lead(session):
    by_id = {lead["id"]: lead for lead in leads(session("peak", "peter"))["leads"]}
    assert by_id["L-1001"]["sales"] == {"status": "claimed_by_other"}
    assert by_id["L-1004"]["sales"] == {"status": "unclaimed"}
    assert by_id["L-1003"]["sales"]["status"] == "mine"


def test_peak_never_lists_event_leads(session):
    for who in ("peter", "romans"):
        ids = [lead["id"] for lead in leads(session("peak", who))["leads"]]
        assert not [i for i in ids if i.startswith("E-")]


def test_peak_serves_only_its_own_fields_besides_sales(session):
    for lead in leads(session("peak", "romans"))["leads"]:
        assert set(lead) == {"id", "visits", "pages", "first_seen", "sales"}


@pytest.mark.mutates
def test_a_viewer_with_no_sales_role_sees_ids_without_contacts(session, dir_admin):
    with dir_admin.without_role("peter", "sales", restore="salesperson"):
        body = leads(session("peak", "peter"))
        assert body["sales_view"] == "unavailable"
        assert [lead["id"] for lead in body["leads"]] == env.PEAK_LEADS
        assert all(lead["sales"] is None for lead in body["leads"])

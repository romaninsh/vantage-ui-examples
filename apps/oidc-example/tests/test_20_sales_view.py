"""What each salesperson sees in sales (rules 4 and 5; DESIGN.md 6a, 6c, 10.1-5)."""

import pytest

from lib import env


def leads(session, who):
    r = session("sales", who).api("sales", "/api/leads")
    assert r.status_code == 200, r.text
    assert "no-store" in r.headers["cache-control"]
    return {lead["id"]: lead for lead in r.json()["leads"]}


@pytest.mark.parametrize("who", ["denis", "peter", "anna"])
def test_every_salesperson_sees_every_peak_lead(session, who):
    seen = leads(session, who)
    assert sorted(i for i in seen if seen[i]["source"] == "peak") == env.PEAK_LEADS


@pytest.mark.parametrize("who,mine,others,unclaimed,events", [
    ("denis", {"L-1001", "L-1002"}, {"L-1003"}, {"L-1004", "L-1005"}, set()),
    ("peter", {"L-1003"}, {"L-1001", "L-1002"}, {"L-1004", "L-1005"}, set()),
    ("anna", set(), {"L-1001", "L-1002", "L-1003"}, {"L-1004", "L-1005"}, {"E-2001", "E-2002"}),
])
def test_rule_4_per_salesperson(session, who, mine, others, unclaimed, events):
    seen = leads(session, who)
    by_status = lambda s, src: {i for i, lead in seen.items() if lead["status"] == s and lead["source"] == src}
    assert by_status("mine", "peak") == mine
    assert by_status("claimed_by_other", "peak") == others
    assert by_status("unclaimed", "peak") == unclaimed
    assert by_status("mine", "event") == events
    assert {i for i, lead in seen.items() if lead["source"] == "event"} == events, "others' event leads are absent"


@pytest.mark.parametrize("who", ["denis", "peter", "anna"])
def test_a_lead_claimed_by_someone_else_carries_nothing_else(session, who):
    for lead in leads(session, who).values():
        if lead["status"] == "claimed_by_other":
            assert set(lead) == {"id", "source", "status"}, lead
        if lead["status"] == "unclaimed":
            assert set(lead) == {"id", "source", "status"}, lead


def test_my_leads_carry_their_contacts(session):
    seen = leads(session, "peter")
    assert seen["L-1003"]["name"] == "Ingrid Solberg"
    assert {"phone", "email"} <= seen["L-1003"].keys()
    assert "claimed_by" not in seen["L-1003"]


def test_anna_works_peak_leads_without_any_peak_role(session):
    browser = session("sales", "anna")
    assert "peak" not in browser.api("sales", "/api/me").json()["roles"]
    assert browser.api("sales", "/api/leads").status_code == 200


def test_the_admin_sees_every_claim_and_who_made_it(session):
    seen = leads(session, "romans")
    assert set(seen) == set(env.PEAK_LEADS) | set(env.EVENT_LEADS)
    for lead_id, owner in {**env.CLAIMS, **env.EVENT_LEADS}.items():
        assert seen[lead_id]["status"] == "claimed"
        assert seen[lead_id]["claimed_by"]["id"] == env.PEOPLE[owner][0]
        assert "name" in seen[lead_id]
    assert seen["L-1004"]["status"] == "unclaimed"

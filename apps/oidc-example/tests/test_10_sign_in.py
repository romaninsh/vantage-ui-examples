"""Signing in to peak and sales through dir and the provider (rule 1; DESIGN.md 6a, 6b)."""

import re
import secrets
from urllib.parse import parse_qs, urlsplit

import pytest

from lib import cluster, env, oauth
from lib.race import at_once, won
from lib.browser import Browser

JWT = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]*")


def test_the_redirect_chain_is_app_dir_provider_dir_app(browser):
    final = browser.sign_in("sales", "peter")
    assert final.status_code == 200
    assert browser.hosts() == [
        "sales.localtest.me",   # /login
        "dir.localtest.me",     # /authorize
        "idp.localtest.me",     # /authorize at the provider
        "dir.localtest.me",     # /callback from the provider
        "sales.localtest.me",   # /callback with dir's code
        "sales.localtest.me",   # /api/me
    ]
    to_dir, to_idp = browser.hops[1].query, browser.hops[2].query
    assert to_dir["client_id"] == "sales" and to_dir["redirect_uri"] == "https://sales.localtest.me/callback"
    assert to_idp["client_id"] == "dir" and to_idp["redirect_uri"] == "https://dir.localtest.me/callback"
    for q in (to_dir, to_idp):
        assert q["response_type"] == "code" and q["code_challenge_method"] == "S256"
        assert "openid" in q["scope"].split()
        assert len(q["state"]) >= 16 and len(q["nonce"]) >= 16 and len(q["code_challenge"]) == 43
    assert to_dir["state"] != to_idp["state"], "dir must not reuse the app's state upstream"
    assert final.json()["sub"] == "p-peter"


def test_session_cookie_is_host_only_secure_httponly_lax(browser):
    browser.sign_in("peak", "peter")
    for host, name in (("peak.localtest.me", "__Host-peak_session"), ("dir.localtest.me", "__Host-dir_sso")):
        raw = next(c for h, c in browser.set_cookies() if h == host and c.startswith(name + "="))
        flags = {f.strip().lower() for f in raw.split(";")[1:]}
        assert {"secure", "httponly", "samesite=lax", "path=/"} <= flags, raw
        assert not any(f.startswith("domain=") for f in flags), raw


def test_no_token_ever_reaches_the_browser(browser):
    """Neither signing in nor signing out puts a token in a URL, a body or a cookie."""
    final = browser.sign_in("sales", "peter")
    seen = [h.url for h in browser.hops] + [h.body for h in browser.hops] + [final.text]
    seen += [h.location or "" for h in browser.hops]
    seen += [raw for _, raw in browser.set_cookies()]
    out = browser.sign_out("sales")
    assert out.status_code == 200
    seen += [h.url for h in browser.hops] + [h.location or "" for h in browser.hops] + [h.body for h in browser.hops]
    for text in seen:
        assert not JWT.search(text), f"a JWT reached the browser: {text[:120]}"
        for key in ("access_token", "refresh_token", "id_token"):
            assert key not in text, "id_token covers id_token_hint too"
    me = final.json()
    assert set(me) == {"sub", "name", "roles"}


def test_logout_refuses_an_id_token_hint(browser):
    """No app may put an ID token in a URL, so dir doesn't accept one."""
    r = browser.get(f"{env.DIR}/logout", params={
        "id_token_hint": oauth.tokens_as("sales", "peter").id_token,
        "client_id": "sales", "post_logout_redirect_uri": f"{env.APP['sales']}/signed-out"})
    assert r.status_code == 400 and not r.is_redirect


def test_logout_needs_dirs_confirmation(session):
    """A third-party page sending the browser to dir's /logout doesn't sign anyone out."""
    browser = session("sales", "peter")
    r = browser.get(f"{env.DIR}/logout", params={
        "client_id": "sales", "post_logout_redirect_uri": f"{env.APP['sales']}/signed-out", "state": "s" * 16})
    assert r.status_code == 200 and set(r.json()["logout"]) >= {"csrf", "client_id", "post_logout_redirect_uri"}
    forged = {**r.json()["logout"], "csrf": "x" * 43}
    assert browser.post(f"{env.DIR}/logout", json=forged, headers={"Origin": env.DIR}).status_code == 403
    assert browser.post(f"{env.DIR}/logout", json=r.json()["logout"], headers={"Origin": env.APP["sales"]}).status_code == 403
    assert browser.api("sales", "/api/me").status_code == 200


@pytest.mark.parametrize("app,who,why", [
    ("peak", "anna", "no role in peak"),
    ("sales", "eve", "not in dir"),
    ("sales", "olga", "switched off in dir"),
    ("sales", "ivan", "provider hasn't verified the address"),
])
def test_refused_sign_in_leaves_no_session(browser, app, who, why):
    final = browser.sign_in(app, who)
    assert final.status_code == 403, why
    callback = next(h for h in browser.hops if h.host == f"{app}.localtest.me" and "/callback" in h.url)
    assert callback.query.get("error") == "access_denied", why
    assert "code" not in callback.query
    assert not browser.has_cookie(f"__Host-{app}_session")
    assert browser.api(app, "/api/me").status_code == 401


def test_first_sign_in_binds_the_provider_account_not_the_address(browser):
    """Mia's two provider accounts share her address. Only Mia signs in as either, and always
    her own account first, so the result doesn't depend on which tests ran before."""
    assert browser.sign_in("sales", account=f"sub:{env.IDP_SUB['mia']}").status_code == 200
    # A different provider account using the same address is someone else.
    other = Browser()
    assert other.sign_in("sales", account=f"sub:{env.IDP_SUB['not-mia']}").status_code == 403


def test_a_changed_address_at_the_provider_is_still_the_same_person(browser):
    assert browser.sign_in("sales", account=f"sub:{env.IDP_SUB['mia']}").status_code == 200
    cluster.idp_set_account(env.IDP_SUB["mia"], email="mia@new.example")
    again = Browser()
    final = again.sign_in("sales", account=f"sub:{env.IDP_SUB['mia']}")
    assert final.status_code == 200 and final.json()["sub"] == "p-mia"


def test_single_sign_on_skips_the_provider_for_the_second_app(session):
    browser = session("sales", "peter")
    browser.hops.clear()
    final = browser.follow(browser.get(f"{env.APP['peak']}/login", params={"return_to": "/api/me"}))
    assert final.status_code == 200
    assert "idp.localtest.me" not in browser.hosts()


def test_the_app_checks_state_on_its_callback(browser):
    first = browser.start_login("sales", "peter")
    last = browser.follow(first, stop_at=f"{env.APP['sales']}/callback")
    location = last.headers["location"]
    tampered = re.sub(r"state=[^&]+", "state=" + secrets.token_urlsafe(16), location)
    r = browser.get(tampered)
    assert r.status_code == 400
    assert not browser.has_cookie("__Host-sales_session")


def test_a_callback_url_works_once(browser):
    first = browser.start_login("sales", "peter")
    last = browser.follow(first, stop_at=f"{env.APP['sales']}/callback")
    callback = last.headers["location"]
    assert browser.get(callback).is_redirect
    assert browser.get(callback).status_code == 400, "the same browser can't use it twice"


def test_a_sign_in_finishes_only_in_the_browser_that_started_it(browser):
    """Login CSRF: an attacker starts a sign-in, stops at the app's callback, and sends the
    link to a victim. The victim's browser lacks the pre-login cookie, so nothing happens."""
    first = browser.start_login("sales", "peter")
    login_cookie = next((raw for raw in first.headers.get_list("set-cookie")
                         if raw.startswith("__Host-sales_login=")), None)
    assert login_cookie, "/login binds the attempt to this browser"
    flags = {f.strip().lower() for f in login_cookie.split(";")[1:]}
    assert {"secure", "httponly", "samesite=lax", "path=/"} <= flags, login_cookie
    callback = browser.follow(first, stop_at=f"{env.APP['sales']}/callback").headers["location"]
    victim = Browser()
    r = victim.get(callback)
    assert r.status_code == 400
    assert not victim.has_cookie("__Host-sales_session")
    assert victim.api("sales", "/api/me").status_code == 401


def test_a_redeemed_code_redeemed_again_revokes_what_it_issued():
    code = oauth.code_for("sales", "peter")
    issued = code.redeem()
    assert issued.status_code == 200
    again = code.redeem()
    assert again.status_code == 400 and again.json()["error"] == "invalid_grant"
    assert oauth.active("sales", issued.json()["access_token"])["active"] is False


def test_a_code_redeemed_several_times_at_once_still_works_once():
    """Single use must hold when the redemptions arrive together, not just one after another:
    exactly one wins, and since the code was used again, what it issued is revoked."""
    code = oauth.code_for("sales", "peter")
    winners = won(at_once(code.redeem))
    assert len(winners) == 1, f"{len(winners)} redemptions of one code succeeded"
    assert oauth.active("sales", winners[0].json()["access_token"])["active"] is False


def test_a_code_needs_its_verifier():
    code = oauth.code_for("sales", "peter")
    r = code.redeem(verifier=oauth.pkce()[0])
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


def test_a_code_needs_its_client():
    """A fresh code (a failed redemption may burn one), with the right verifier, at the wrong client."""
    code = oauth.code_for("sales", "peter")
    r = code.redeem(client_id="peak")
    assert r.status_code == 400 and r.json()["error"] == "invalid_grant"


@pytest.mark.parametrize("change,expect", [
    ({"redirect_uri": "https://evil.example/callback"}, "no-redirect"),  # never redirect to an unregistered URI
    ({"client_id": "nobody"}, "no-redirect"),
    ({"client_id": "ingestor", "redirect_uri": "https://peak.localtest.me/callback"}, "no-redirect"),  # nobody signs in to it
    ({"code_challenge": None}, "invalid_request"),                      # PKCE is required
    ({"code_challenge_method": "plain"}, "invalid_request"),
    ({"response_type": "token"}, "unsupported_response_type"),          # no implicit flow
    ({"scope": "profile"}, "invalid_scope"),                            # openid is required
])
def test_dir_authorize_refuses_bad_requests(browser, change, expect):
    params = {
        "response_type": "code", "client_id": "sales", "redirect_uri": f"{env.APP['sales']}/callback",
        "scope": "openid", "state": "s" * 16, "nonce": "n" * 16,
        "code_challenge": oauth.pkce()[1], "code_challenge_method": "S256",
    }
    params.update(change)
    params = {k: v for k, v in params.items() if v is not None}
    r = browser.get(f"{env.DIR}/authorize", params=params)
    if expect == "no-redirect":
        assert r.status_code == 400 and not r.is_redirect
    else:
        assert r.is_redirect
        assert parse_qs(urlsplit(r.headers["location"]).query)["error"] == [expect]


def test_login_refuses_an_open_redirect(browser):
    r = browser.get(f"{env.APP['peak']}/login", params={"return_to": "https://evil.example/"})
    assert r.status_code == 400


def test_api_without_a_session_is_401(browser):
    for app in env.APP:
        r = browser.api(app, "/api/leads")
        assert r.status_code == 401


def test_logout_needs_the_apps_origin(session):
    browser = session("peak", "peter")
    assert browser.post(f"{env.APP['peak']}/logout").status_code == 403
    assert browser.api("peak", "/api/me").status_code == 200


def test_logout_ends_every_app_and_the_sso_session(session):
    browser = session("sales", "peter")
    assert browser.follow(browser.get(f"{env.APP['peak']}/login", params={"return_to": "/api/me"})).status_code == 200
    out = browser.sign_out("sales")
    assert out.status_code == 200 and out.json() == {"signed_out": True}
    assert browser.api("sales", "/api/me").status_code == 401
    assert browser.api("peak", "/api/me").status_code == 401, "peak's tokens die with the SSO session"
    browser.hops.clear()
    browser.follow(browser.get(f"{env.APP['peak']}/login", params={"return_to": "/api/me"}))
    assert "idp.localtest.me" in browser.hosts(), "dir must ask the provider again"

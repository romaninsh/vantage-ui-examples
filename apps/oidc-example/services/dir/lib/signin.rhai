// Sign-in steps shared by /authorize (an SSO session already there) and /callback (just made).
// Lib helpers can't call table(), so `t` carries the handles: `tables()` in each action.

// `uri` with `params` added to its query.
fn back(uri, params) {
  let joiner = if uri.contains("?") { "&" } else { "?" };
  uri + joiner + url_query(params)
}

// The live SSO session a __Host-dir_sso cookie value points at, or ().
fn sso_of(t, cookie, now) {
  if cookie == () { return (); }
  let sso = t.sso_session.get(hash_secret(cookie));
  if sso == () || sso.ended_at != () || sso.expires_at <= now { return (); }
  sso
}

// What a token hangs off is still live: the code or token it came from (`parent`), and the SSO
// session it was issued under. `t` needs `token` and `sso_session`.
fn alive(t, token, now) {
  if token.parent != () {
    let parent = t.token.get(token.parent);
    if parent == () || parent.revoked_at != () { return false; }
  }
  if token.sso_session != () {
    let sso = t.sso_session.get(token.sso_session);
    if sso == () || sso.ended_at != () { return false; }
  }
  true
}

// Rule 1: the person is active and holds a role in the client's app.
fn admitted(t, person_id, client_id) {
  let person = t.person.get(person_id);
  // `active` reads back as SQLite's 0/1 although the column is `type: bool`.
  if person == () || !(person.active == true || person.active == 1) { return false; }
  t.role.where("person_id", person_id).where("app_id", client_id).first() != ()
}

// The redirect that answers the app's authorization request `req` for `person_id`: a code,
// or `access_denied` (recorded) when rule 1 refuses.
fn answer(t, req, person_id, sso_id, now) {
  if !admitted(t, person_id, req.client_id) {
    t.audit_event.insert(#{
      at: now, actor: person_id, action: "sign_in_refused",
      detail: to_json(#{ client_id: req.client_id, rule: 1 }),
    });
    return back(req.redirect_uri, #{ error: "access_denied", state: req.state });
  }
  let code = random_string(43);
  t.token.insert(#{
    hash: hash_secret(code), kind: "code", sub: person_id, client_id: req.client_id,
    aud: req.client_id, scope: req.scope, sso_session: sso_id,
    code_challenge: req.code_challenge, redirect_uri: req.redirect_uri, nonce: req.nonce,
    issued_at: now, expires_at: now + 60,
  });
  t.audit_event.insert(#{
    at: now, actor: person_id, action: "sign_in", detail: to_json(#{ client_id: req.client_id }),
  });
  back(req.redirect_uri, #{ code: code, state: req.state })
}

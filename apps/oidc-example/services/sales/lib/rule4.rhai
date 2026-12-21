// Rule 4 (README.md): what `viewer` sees of a peak lead, given its claim (or ()). An admin
// sees every claim and who made it; a salesperson sees only their own claim's contacts.

fn contacts(c) {
  #{ name: c.name, phone: c.phone, email: c.email }
}

fn peak_lead(id, claim, viewer, admin) {
  let lead = #{ id: id, source: "peak" };
  if claim == () { return lead + #{ status: "unclaimed" }; }
  if claim.claimed_by == viewer { return lead + #{ status: "mine" } + contacts(claim); }
  if admin {
    return lead + #{ status: "claimed", claimed_by: #{ id: claim.claimed_by, name: claim.claimed_by_name } }
           + contacts(claim);
  }
  lead + #{ status: "claimed_by_other" }
}

// An event lead, for its creator or the admin; () for anyone else.
fn event_lead(e, viewer, admin) {
  let lead = #{ id: e.id, source: "event", event: e.event };
  if e.created_by == viewer { return lead + #{ status: "mine" } + contacts(e); }
  if admin {
    return lead + #{ status: "claimed", claimed_by: #{ id: e.created_by, name: e.created_by_name } }
           + contacts(e);
  }
  ()
}

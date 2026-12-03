// Image tokens in a ticket's description: `![](image:<uuid>)` (spec §17 goal 3).
// The description is plain text plus these tokens; the frontend swaps each for the
// URL the ticket's `image_urls` carries.

// Whether `s` is a UUID's text form: 36 characters, hex digits and four dashes.
fn is_uuid(s) {
    if s.len() != 36 { return false; }
    let i = 0;
    for c in s.chars() {
        let dash = i == 8 || i == 13 || i == 18 || i == 23;
        if dash {
            if c != '-' { return false; }
        } else if !"0123456789abcdef".contains(c) {
            return false;
        }
        i += 1;
    }
    true
}

// The image ids the tokens of `text` name, in order, each once.
fn ids(text) {
    let out = [];
    if text == () { return out; }
    let parts = text.split("![](image:");
    for i in 1..parts.len() {
        let p = parts[i];
        if p.len() > 36 && p.sub_string(36, 1) == ")" {
            let id = p.sub_string(0, 36);
            if is_uuid(id) && !out.contains(id) { out.push(id); }
        }
    }
    out
}

// `text` as a description keeps it: markup dropped (html::text), image tokens kept,
// and any other `![…](…)` image removed.
fn clean(text) {
    if text == () { return ""; }
    let rest = html::text(text);
    let out = "";
    loop {
        let at = rest.index_of("![");
        if at < 0 { out += rest; break; }
        out += rest.sub_string(0, at);
        rest = rest.sub_string(at);
        if rest.starts_with("![](image:") && rest.len() >= 47
            && is_uuid(rest.sub_string(10, 36)) && rest.sub_string(46, 1) == ")" {
            out += rest.sub_string(0, 47);
            rest = rest.sub_string(47);
            continue;
        }
        let link = rest.index_of("](");
        let close = rest.index_of(")");
        if link > 0 && close > link {
            rest = rest.sub_string(close + 1);
        } else {
            out += "![";
            rest = rest.sub_string(2);
        }
    }
    out
}

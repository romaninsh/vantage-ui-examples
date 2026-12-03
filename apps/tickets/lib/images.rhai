// Image helpers for the upload, thumbnail and save actions.

// The image types the app takes: jpg, png and webp.
fn accepted(content_type) {
    ["image/jpeg", "image/png", "image/webp"].contains(content_type)
}

// The most bytes an image may have: the DB store keeps files in the row, up to 20 MB.
fn max_size() {
    20971520
}

// The content type the first bytes of `bytes` (a blob) say, or () for anything
// that isn't a JPEG, PNG or WebP.
fn sniff(bytes) {
    if bytes == () || bytes.len() < 12 { return (); }
    if bytes[0] == 0xFF && bytes[1] == 0xD8 && bytes[2] == 0xFF { return "image/jpeg"; }
    if bytes[0] == 0x89 && bytes[1] == 0x50 && bytes[2] == 0x4E && bytes[3] == 0x47 { return "image/png"; }
    if bytes[0] == 0x52 && bytes[1] == 0x49 && bytes[2] == 0x46 && bytes[3] == 0x46
        && bytes[8] == 0x57 && bytes[9] == 0x45 && bytes[10] == 0x42 && bytes[11] == 0x50 {
        return "image/webp";
    }
    ()
}

// The caller's user id as an int (session.uid is text), or a refusal when the
// session has none (the desktop with nobody picked in the title bar).
fn uid_of(uid) {
    if uid == () { throw "Pick who you are in the title bar first"; }
    parse_int(`${uid}`)
}

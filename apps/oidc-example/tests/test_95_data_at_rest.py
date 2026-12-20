"""What each database may hold (rules 2, 3 and 8; DESIGN.md 10.19). The harness mounts
data/ read-only. Each check reads a private copy of the database and its write-ahead log, so
it sees rows and schema changes the service hasn't checkpointed yet, without disturbing it."""

import hashlib
import shutil
import sqlite3
import tempfile
from pathlib import Path

from lib import env, oauth

PERSONAL = {"name", "phone", "email", "contact", "first_name", "last_name"}


def db(service: str) -> sqlite3.Connection:
    copy = Path(tempfile.mkdtemp(prefix=f"{service}-")) / f"{service}.sqlite"
    for suffix in ("", "-wal"):
        source = Path(f"/data/{service}.sqlite{suffix}")
        if source.exists():
            shutil.copyfile(source, f"{copy}{suffix}")
    return sqlite3.connect(copy)


def columns(service: str) -> dict[str, set[str]]:
    con = db(service)
    tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {t: {r[1] for r in con.execute(f"PRAGMA table_info('{t}')")} for t in tables}


def test_peak_has_no_personal_columns():
    for table, cols in columns("peak").items():
        assert not cols & PERSONAL, f"peak.{table} holds {cols & PERSONAL}"


def test_sales_keeps_no_copy_of_peaks_lead_list():
    cols = columns("sales")
    assert not any({"visits", "pages", "first_seen"} & c for c in cols.values())
    claimed = {r[0] for r in db("sales").execute("SELECT lead_id FROM claim")}
    assert claimed <= set(env.PEAK_LEADS) and len(claimed) == len(env.CLAIMS)


def on_disk(service: str) -> bytes:
    """The database file and its write-ahead log, where fresh rows land first."""
    data = b""
    for suffix in ("", "-wal"):
        try:
            with open(f"/data/{service}.sqlite{suffix}", "rb") as f:
                data += f.read()
        except FileNotFoundError:
            pass
    return data


def test_dir_stores_token_hashes_not_tokens():
    value = oauth.tokens_as("sales", "peter").access_token
    disk = on_disk("dir")
    assert value.encode() not in disk
    assert hashlib.sha256(value.encode()).hexdigest().encode() in disk


def test_the_apps_store_session_ids_hashed(session):
    browser = session("peak", "peter")
    cookie = next(c.value for c in browser.http.cookies.jar if c.name == "__Host-peak_session")
    assert cookie.encode() not in on_disk("peak")
    hashed = hashlib.sha256(cookie.encode()).hexdigest()
    assert db("peak").execute("SELECT 1 FROM session WHERE id = ?", (hashed,)).fetchone(), \
        "the session is stored under the cookie's hash"

"""Atomic private SQLite snapshot for prepared public domain items.

Only allowlisted structured fields are persisted. Raw bodies, Markdown,
contacts and external URLs are never copied into the snapshot.
"""

from datetime import date, datetime
import os
from pathlib import Path
import re
import sqlite3
import tempfile

SCHEMA_VERSION = 1

SCOPES = {
    "program",
    "faculty",
    "cluster",
    "division",
    "round",
    "cohort",
    "unknown",
}
RULES = {
    "required",
    "preferred",
    "excluded",
    "mentioned",
    "all",
    "unspecified",
    "unknown",
}
EVIDENCE_SOURCES = {"announcement", "guide", "poster"}

CONTACT_RE = re.compile(
    r"(?<!\d)(?:\+?62[\s.()–—/_-]*|0[\s.()–—/_-]*)?8(?:[\s.()–—/_-]*\d){8,13}(?!\d)|"
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+|"
    r"(?:https?://)?(?:api\.whatsapp\.com/send|wa\.me|t\.me)/?\S*|"
    r"(?<![\w.])@[\w.]{2,}",
    re.I,
)
URL_RE = re.compile(
    r"(?:https?://|www\.)\S+|"
    r"\b(?:bit\.ly|forms\.gle|s\.id|linktr\.ee)/\S+",
    re.I,
)


def _clean_text(value, limit):
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("text field must be a string or null")
    text = CONTACT_RE.sub("[kontak disamarkan]", value)
    text = URL_RE.sub("[tautan]", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit] if text else None


def _require_id(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _optional_int(value, field):
    if value is None:
        return None
    if type(value) is not int:
        raise ValueError(f"{field} must be an integer or null")
    return value


def _optional_date(value, field):
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO date string or null")
    try:
        date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} is not an ISO date") from exc
    return value


def _optional_datetime(value, field):
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO datetime string or null")
    try:
        datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} is not an ISO datetime") from exc
    return value


def _prepare_event(event):
    if not isinstance(event, dict):
        raise ValueError("event must be an object")
    kind = _clean_text(event.get("kind"), 64) or "unknown"
    day = _optional_date(event.get("date"), "event.date")
    if day is None:
        raise ValueError("event.date is required")
    end_day = _optional_date(event.get("endDate"), "event.endDate")
    at = _optional_datetime(event.get("at"), "event.at")
    timezone = _clean_text(event.get("timezone"), 64)
    precision = _clean_text(event.get("precision"), 16) or (
        "minute" if at else "date"
    )
    if precision not in {"date", "minute"}:
        raise ValueError("event.precision must be date or minute")
    source = _clean_text(event.get("source"), 32) or "announcement"
    if source not in EVIDENCE_SOURCES:
        source = "announcement"
    revised = event.get("revised", False)
    if not isinstance(revised, bool):
        raise ValueError("event.revised must be a boolean")
    return (kind, day, end_day, at, timezone, precision, source, int(revised))


def _prepare_evidence(evidence):
    if evidence is None:
        return None
    if not isinstance(evidence, dict):
        raise ValueError("eligibility evidence must be an object or null")
    quote = _clean_text(evidence.get("quote"), 240) or ""
    topic = _clean_text(evidence.get("topic"), 80)
    source = _clean_text(evidence.get("source"), 32) or "announcement"
    if source not in EVIDENCE_SOURCES:
        source = "announcement"
    page = _optional_int(evidence.get("page"), "evidence.page")
    if page is not None and page < 0:
        raise ValueError("evidence.page must be non-negative")
    return (quote, topic, source, page)


def _prepare_rule(rule):
    if not isinstance(rule, dict):
        raise ValueError("eligibility rule must be an object")
    scope = _clean_text(rule.get("scope"), 32) or "unknown"
    if scope not in SCOPES:
        raise ValueError(f"unknown eligibility scope: {scope}")
    rule_name = _clean_text(rule.get("rule"), 32) or "unknown"
    if rule_name not in RULES:
        raise ValueError(f"unknown eligibility rule: {rule_name}")
    target = _clean_text(rule.get("target"), 160)
    order = _optional_int(rule.get("order"), "eligibility.order")
    evidence = _prepare_evidence(rule.get("evidence"))
    return (scope, target, rule_name, order, evidence)


def _prepare(items):
    if not isinstance(items, (list, tuple)):
        raise ValueError("items must be a list or tuple")
    rows = []
    seen = set()
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("each item must be an object")
        item_id = _require_id(item.get("id"), "id")
        if item_id in seen:
            raise ValueError(f"duplicate id: {item_id}")
        seen.add(item_id)
        raw_latest = item.get("latestId")
        if raw_latest is None or (
            isinstance(raw_latest, str) and not raw_latest.strip()
        ):
            latest_id = item_id
        else:
            latest_id = _require_id(raw_latest, "latestId")
        title = _clean_text(item.get("title"), 300)
        year = _optional_int(item.get("year"), "year")
        period = _optional_int(item.get("period"), "period")
        province = _clean_text(item.get("province"), 120)
        status = _clean_text(item.get("status"), 32) or "unknown"
        starts = _optional_date(item.get("starts"), "starts")

        events = item.get("events")
        if events is None:
            events = []
        if not isinstance(events, (list, tuple)):
            raise ValueError("events must be a list or null")
        prepared_events = [_prepare_event(event) for event in events]

        rules = item.get("eligibilityRules")
        if rules is None:
            rules = []
        if not isinstance(rules, (list, tuple)):
            raise ValueError("eligibilityRules must be a list or null")
        prepared_rules = [_prepare_rule(rule) for rule in rules]

        rows.append(
            {
                "id": item_id,
                "latest_id": latest_id,
                "title": title,
                "year": year,
                "period": period,
                "province": province,
                "status": status,
                "starts": starts,
                "events": prepared_events,
                "rules": prepared_rules,
            }
        )

    by_id = {row["id"]: row for row in rows}
    for row in rows:
        target = row["latest_id"]
        if target not in by_id:
            raise ValueError(f"alias {row['id']} references missing canonical {target}")
        if by_id[target]["latest_id"] != target:
            raise ValueError(f"alias {row['id']} target {target} is not canonical")
    return rows


SCHEMA = """
CREATE TABLE metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE campaigns (
    campaign_id TEXT PRIMARY KEY,
    team_id TEXT NOT NULL UNIQUE,
    title TEXT,
    year INTEGER,
    period INTEGER,
    province TEXT,
    status TEXT NOT NULL,
    starts TEXT
);
CREATE TABLE announcements (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
    title TEXT,
    year INTEGER,
    period INTEGER,
    province TEXT,
    status TEXT NOT NULL,
    starts TEXT,
    is_canonical INTEGER NOT NULL CHECK (is_canonical IN (0, 1))
);
CREATE TABLE aliases (
    alias_id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL REFERENCES campaigns(campaign_id),
    CHECK (alias_id <> campaign_id)
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY,
    announcement_id TEXT NOT NULL REFERENCES announcements(id),
    kind TEXT NOT NULL,
    date TEXT NOT NULL,
    end_date TEXT,
    at TEXT,
    timezone TEXT,
    precision TEXT NOT NULL CHECK (precision IN ('date', 'minute')),
    source TEXT NOT NULL,
    revised INTEGER NOT NULL CHECK (revised IN (0, 1))
);
CREATE TABLE evidence (
    id INTEGER PRIMARY KEY,
    announcement_id TEXT NOT NULL REFERENCES announcements(id),
    quote TEXT NOT NULL,
    topic TEXT,
    source TEXT NOT NULL,
    page INTEGER
);
CREATE TABLE eligibility_rules (
    id INTEGER PRIMARY KEY,
    announcement_id TEXT NOT NULL REFERENCES announcements(id),
    scope TEXT NOT NULL,
    target TEXT,
    rule TEXT NOT NULL,
    sort_order INTEGER,
    evidence_id INTEGER REFERENCES evidence(id)
);
"""


def _write_db(path, rows):
    con = sqlite3.connect(path)
    try:
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA journal_mode = DELETE")
        con.executescript(SCHEMA)
        con.execute("BEGIN")
        con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

        canonical = [row for row in rows if row["id"] == row["latest_id"]]
        aliases = [row for row in rows if row["id"] != row["latest_id"]]
        event_count = sum(len(row["events"]) for row in rows)
        rule_count = sum(len(row["rules"]) for row in rows)
        evidence_count = sum(
            1
            for row in rows
            for rule in row["rules"]
            if rule[4] is not None
        )

        for row in canonical:
            con.execute(
                "INSERT INTO campaigns VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["latest_id"],
                    row["latest_id"],
                    row["title"],
                    row["year"],
                    row["period"],
                    row["province"],
                    row["status"],
                    row["starts"],
                ),
            )
        for row in rows:
            con.execute(
                "INSERT INTO announcements VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    row["id"],
                    row["latest_id"],
                    row["title"],
                    row["year"],
                    row["period"],
                    row["province"],
                    row["status"],
                    row["starts"],
                    int(row["id"] == row["latest_id"]),
                ),
            )
        for row in aliases:
            con.execute(
                "INSERT INTO aliases VALUES (?, ?)",
                (row["id"], row["latest_id"]),
            )
        for row in rows:
            for event in row["events"]:
                con.execute(
                    "INSERT INTO events (announcement_id, kind, date, end_date, at, "
                    "timezone, precision, source, revised) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (row["id"], *event),
                )
            for scope, target, rule_name, order, evidence in row["rules"]:
                evidence_id = None
                if evidence is not None:
                    cur = con.execute(
                        "INSERT INTO evidence (announcement_id, quote, topic, source, page) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (row["id"], *evidence),
                    )
                    evidence_id = cur.lastrowid
                con.execute(
                    "INSERT INTO eligibility_rules (announcement_id, scope, target, rule, "
                    "sort_order, evidence_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (row["id"], scope, target, rule_name, order, evidence_id),
                )

        counts = {
            "announcements": len(rows),
            "campaigns": len(canonical),
            "aliases": len(aliases),
            "events": event_count,
            "eligibility_rules": rule_count,
            "evidence": evidence_count,
        }
        metadata = {"schema_version": str(SCHEMA_VERSION), **{k: str(v) for k, v in counts.items()}}
        con.executemany("INSERT INTO metadata VALUES (?, ?)", metadata.items())

        for table, expected in counts.items():
            actual = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            if actual != expected:
                raise RuntimeError(f"count invariant failed for {table}")
        stored = dict(con.execute("SELECT key, value FROM metadata").fetchall())
        for key, expected in metadata.items():
            if stored.get(key) != expected:
                raise RuntimeError(f"metadata invariant failed for {key}")
        if con.execute(
            "SELECT COUNT(*) FROM announcements WHERE is_canonical = 1"
        ).fetchone()[0] != len(canonical):
            raise RuntimeError("canonical announcement count mismatch")
        if con.execute(
            "SELECT COUNT(*) FROM campaigns c WHERE ("
            "SELECT COUNT(*) FROM announcements a WHERE a.campaign_id = c.campaign_id "
            "AND a.is_canonical = 1) <> 1"
        ).fetchone()[0]:
            raise RuntimeError("campaign canonical invariant failed")
        if con.execute(
            "SELECT COUNT(*) FROM aliases a LEFT JOIN campaigns c "
            "ON c.campaign_id = a.campaign_id WHERE c.campaign_id IS NULL"
        ).fetchone()[0]:
            raise RuntimeError("alias canonical invariant failed")
        if con.execute("PRAGMA foreign_key_check").fetchall():
            raise RuntimeError("foreign key check failed")
        if con.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise RuntimeError("quick_check failed")
        con.execute("COMMIT")
    except BaseException:
        try:
            con.execute("ROLLBACK")
        except sqlite3.Error:
            pass
        raise
    finally:
        con.close()


def write_snapshot(items, path):
    """Validate items and atomically replace path with a private SQLite snapshot."""
    rows = _prepare(items)
    target = Path(path)
    parent = target.parent
    if not parent.is_dir():
        raise ValueError("snapshot parent directory does not exist")
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=parent
    )
    os.close(fd)
    temp = Path(temp_name)
    try:
        os.chmod(temp, 0o600)
        _write_db(temp, rows)
        os.chmod(temp, 0o600)
        with open(temp, "rb") as handle:
            os.fsync(handle.fileno())
        os.replace(temp, target)
        try:
            dir_fd = os.open(parent, os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass
    except BaseException:
        for suffix in ("", "-journal", "-wal", "-shm"):
            try:
                Path(str(temp) + suffix).unlink()
            except FileNotFoundError:
                pass
        raise
    return target

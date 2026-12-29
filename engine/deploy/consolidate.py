#!/usr/bin/python3
"""Private atomic derived SQLite snapshot from Radar + static web release.

Reads Radar SQLite/JSON/vision metadata read-only and writes
<root>/data/consolidated.sqlite (0600, temp file + os.replace). No raw post
bodies, media_json, analyses, outbox, raw Markdown, model output or secrets.
"""
import argparse, hashlib, json, os, re, sqlite3, tempfile
from datetime import datetime, timezone
from pathlib import Path
SOURCE = "biro-jodoh-kkn-ugm"
CHANNEL = "https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D"
SCHEMA_VERSION = 2
DIGEST = re.compile(r"[0-9a-f]{64}")
PDF = re.compile(r"([0-9a-f]{64})\.pdf")
SCHEMA = """
PRAGMA foreign_keys=ON;
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE sources(source_key TEXT PRIMARY KEY, channel_url TEXT NOT NULL, last_success TEXT, coverage TEXT NOT NULL);
CREATE TABLE posts(post_id TEXT PRIMARY KEY, source_key TEXT NOT NULL, external_id TEXT NOT NULL, current_revision_hash TEXT, first_seen TEXT, last_seen TEXT, UNIQUE(source_key,external_id));
CREATE TABLE revisions(revision_id TEXT PRIMARY KEY, post_id TEXT NOT NULL REFERENCES posts(post_id), source_key TEXT NOT NULL, external_id TEXT NOT NULL, revision_hash TEXT NOT NULL, published_at TEXT, source_url TEXT, provenance TEXT, received_at TEXT, withdrawn INTEGER NOT NULL DEFAULT 0, is_current INTEGER NOT NULL DEFAULT 0, UNIQUE(source_key,external_id,revision_hash));
CREATE TABLE documents(digest TEXT PRIMARY KEY, kind TEXT NOT NULL, total_pages INTEGER, done_pages INTEGER, method TEXT, status TEXT, updated_at TEXT); CREATE TABLE post_documents(post_id TEXT NOT NULL REFERENCES posts(post_id), digest TEXT NOT NULL REFERENCES documents(digest), role TEXT NOT NULL, url TEXT, status TEXT, body_hash TEXT, verified INTEGER, PRIMARY KEY(post_id,digest,role));
CREATE TABLE evidence(evidence_id TEXT PRIMARY KEY, document_digest TEXT REFERENCES documents(digest), topic TEXT, page INTEGER, text TEXT, source TEXT NOT NULL); CREATE TABLE post_evidence(post_id TEXT NOT NULL REFERENCES posts(post_id), evidence_id TEXT NOT NULL REFERENCES evidence(evidence_id), PRIMARY KEY(post_id,evidence_id));
CREATE TABLE revision_events(event_id TEXT PRIMARY KEY, revision_id TEXT NOT NULL REFERENCES revisions(revision_id), post_id TEXT NOT NULL REFERENCES posts(post_id), kind TEXT NOT NULL, occurred_at TEXT); CREATE TABLE web_ids(id TEXT PRIMARY KEY, in_items INTEGER NOT NULL DEFAULT 0, in_history INTEGER NOT NULL DEFAULT 0, known INTEGER NOT NULL DEFAULT 0);
CREATE TABLE web_items(id TEXT PRIMARY KEY REFERENCES web_ids(id), latest_id TEXT REFERENCES web_ids(id), repeat_count INTEGER, title TEXT, location TEXT, period INTEGER, year INTEGER, kind TEXT, kind_label TEXT, deadline TEXT, status TEXT, published_at TEXT, province TEXT, region TEXT, has_link INTEGER, apply_url TEXT, guide_url TEXT, guide_method TEXT, guide_pages INTEGER, guide_analyzed INTEGER, hermes INTEGER, programs TEXT, excluded_programs TEXT, clusters TEXT, all_programs INTEGER, topics TEXT);
CREATE TABLE events(event_id TEXT PRIMARY KEY, post_id TEXT NOT NULL REFERENCES web_ids(id), latest_id TEXT REFERENCES web_ids(id), published_at TEXT, deadline TEXT, title TEXT, province TEXT, kind_label TEXT); CREATE TABLE aliases(alias_id TEXT PRIMARY KEY REFERENCES web_ids(id), canonical_id TEXT NOT NULL REFERENCES web_ids(id), source TEXT NOT NULL);
CREATE TABLE groups(group_id TEXT PRIMARY KEY REFERENCES web_ids(id), repeat_count INTEGER); CREATE TABLE group_members(group_id TEXT NOT NULL REFERENCES groups(group_id), member_id TEXT NOT NULL REFERENCES web_ids(id), PRIMARY KEY(group_id,member_id));
CREATE TABLE document_processing(digest TEXT PRIMARY KEY REFERENCES documents(digest), source_hash TEXT, local_status TEXT NOT NULL, local_pages INTEGER, unreadable_pages INTEGER, ai_status TEXT NOT NULL, ai_chunks_done INTEGER, ai_chunks_total INTEGER, local_facts INTEGER NOT NULL, ai_facts INTEGER NOT NULL);
CREATE TABLE schedule_events(event_id TEXT PRIMARY KEY, team_id TEXT NOT NULL REFERENCES web_items(id), kind TEXT NOT NULL, date TEXT NOT NULL, end_date TEXT, at TEXT, timezone TEXT, source TEXT, revised INTEGER NOT NULL);
CREATE TABLE reconciliation(metric TEXT PRIMARY KEY, expected INTEGER NOT NULL, actual INTEGER NOT NULL, ok INTEGER NOT NULL);
"""

def digest(*parts):
    return hashlib.sha256(b"\0".join(str(p).encode("utf-8") for p in parts) + b"\0").hexdigest()
def post_id(eid): return hashlib.sha256(eid.encode("utf-8")).hexdigest()[:10]
def revision_id(sk, eid, rh): return digest(sk, eid, rh)[:32]
def _s(v): return v if isinstance(v, str) else None
def _i(v): return v if type(v) is int else None
def _b(v): return int(bool(v)) if v is not None else None
def _j(v): return json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, list) else None
def _json(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default
def _ro(path):
    con = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10); con.row_factory = sqlite3.Row; con.execute("PRAGMA query_only=ON"); return con
def _rows(con, sql, params=()):
    try: return [dict(r) for r in con.execute(sql, params)]
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc): return []
        raise
ITEM_FIELDS = [("latest_id","latestId",_s),("repeat_count","repeatCount",_i),("title","title",_s),("location","location",_s),("period","period",_i),("year","year",_i),("kind","kind",_s),("kind_label","kindLabel",_s),("deadline","deadline",_s),("status","status",_s),("published_at","publishedAt",_s),("province","province",_s),("region","region",_s),("has_link","hasLink",_b),("apply_url","applyUrl",_s),("guide_url","guideUrl",_s),("guide_method","guideMethod",_s),("guide_pages","guidePages",_i),("guide_analyzed","guideAnalyzed",_b),("hermes","hermes",_b),("programs","programs",_j),("excluded_programs","excludedPrograms",_j),("clusters","clusters",_j),("all_programs","allPrograms",_b),("topics","topics",_j)]

def _radar(root):
    if not (db := root / "data/radar.sqlite").is_file(): raise FileNotFoundError(str(db))
    con = _ro(db)
    try:
        srcs = _rows(con, "SELECT source_key,channel_url,last_success,coverage FROM sources")
        allowed = {r["source_key"] for r in srcs if r["channel_url"] == CHANNEL} if srcs else {SOURCE}
        srcs = [r for r in srcs if r["source_key"] in allowed] or ([dict(source_key=SOURCE, channel_url=CHANNEL, last_success=None, coverage="unknown")] if allowed else [])
        if not allowed: return srcs, [], []
        marks, args = ",".join("?" * len(allowed)), tuple(sorted(allowed))
        posts = _rows(con, f"SELECT source_key,external_id,current_hash,first_seen,last_seen FROM posts WHERE source_key IN ({marks})", args)
        revs = _rows(con, f"SELECT source_key,external_id,revision_hash,published_at,source_url,provenance,received_at,withdrawn FROM revisions WHERE source_key IN ({marks})", args)
        return srcs, posts, revs
    finally: con.close()
def _vision(root):
    if not (path := root / "data/vision/archive.sqlite").is_file(): return []
    con = _ro(path)
    try: return _rows(con, "SELECT digest,kind,total,done,updated FROM documents")
    finally: con.close()

def build(root, web):
    root, web = Path(root), Path(web)
    srcs, posts, revs = _radar(root)
    data = _json(web / "data.json", None)
    if not isinstance(data, dict): raise ValueError("web data.json missing or invalid")
    items, aliases_in = data.get("items") or [], data.get("aliases") or {}
    history = _json(web / "history.json", [])
    if not isinstance(history, list): raise ValueError("history.json must be a list")
    post_rows, rev_rows = {}, {}
    for p in posts:
        pid = post_id(p["external_id"]); post_rows[pid] = dict(post_id=pid, source_key=p["source_key"], external_id=p["external_id"], current_revision_hash=p.get("current_hash"), first_seen=p.get("first_seen"), last_seen=p.get("last_seen"))
    for r in revs:
        pid = post_id(r["external_id"]); post_rows.setdefault(pid, dict(post_id=pid, source_key=r["source_key"], external_id=r["external_id"], current_revision_hash=None, first_seen=None, last_seen=None)); rid = revision_id(r["source_key"], r["external_id"], r["revision_hash"])
        rev_rows[rid] = dict(revision_id=rid, post_id=pid, source_key=r["source_key"], external_id=r["external_id"], revision_hash=r["revision_hash"], published_at=r.get("published_at"), source_url=r.get("source_url"), provenance=r.get("provenance"), received_at=r.get("received_at"), withdrawn=int(bool(r.get("withdrawn"))), is_current=int(r.get("revision_hash") == post_rows[pid].get("current_revision_hash")))
    post_ids = set(post_rows); rev_events = {}
    for r in rev_rows.values():
        for kind, ts in (("published", r["published_at"]), ("observed", r["received_at"])):
            if ts: eid = digest(r["revision_id"], kind, ts)[:32]; rev_events[eid] = dict(event_id=eid, revision_id=r["revision_id"], post_id=r["post_id"], kind=kind, occurred_at=ts)
        if r["withdrawn"]:
            ts = r["received_at"] or r["published_at"]; eid = digest(r["revision_id"], "withdrawn", ts or "")[:32]; rev_events[eid] = dict(event_id=eid, revision_id=r["revision_id"], post_id=r["post_id"], kind="withdrawn", occurred_at=ts)
    cache = root / "data/guidebooks"
    index, gsrc = _json(cache / "index.json", {}), _json(cache / "sources.json", {})
    analysis, hres = _json(cache / "analysis.json", {}), _json(cache / "hermes/results.json", {})
    posters, pev = _json(root / "data/vision/posters.json", {}), _json(root / "data/vision/evidence.json", {})
    docs, links, ev, pe = {}, {}, {}, set()
    processing = {}
    def add_doc(d, kind, **kw):
        if not isinstance(d, str) or not DIGEST.fullmatch(d): return None
        cur = docs.setdefault(d, dict(digest=d, kind=kind, total_pages=None, done_pages=None, method=None, status=None, updated_at=None))
        cur.update({k: v for k, v in kw.items() if v is not None}); return d
    def add_ev(d, post, topic, page, text, source):
        if not isinstance(text, str) or (page is not None and type(page) is not int): return
        topic = _s(topic); d = d if d in docs else None; key = (d or "", topic or "", page if page is not None else "", text); eid = digest(*((post or "",) + key if not d else key))[:32]
        ev.setdefault(eid, dict(evidence_id=eid, document_digest=d, topic=topic, page=page, text=text, source=source))
        if post in post_ids: pe.add((post, eid))
    def coverage(d, rec):
        cv, lc = rec.get("coverage") or {}, rec.get("local_coverage") or {}
        if not isinstance(cv,dict) or not isinstance(lc,dict): return
        local_ok=(lc.get("schema")==1 and lc.get("status")=="complete" and lc.get("source_hash")==cv.get("source_hash") and isinstance(cv.get("source_hash"),str) and len(cv["source_hash"])==64 and lc.get("pages_total")==cv.get("pages_total") and lc.get("pages_checked")==cv.get("pages_readable"))
        ai_ok=(cv.get("schema")==3 and cv.get("status")=="complete" and cv.get("chunks_done")==cv.get("chunks_total") and cv.get("pages_covered")==cv.get("pages_readable") and cv.get("chars_covered")==cv.get("chars_total"))
        processing[d]=dict(digest=d,source_hash=_s(cv.get("source_hash")),local_status="complete" if local_ok else "pending",
            local_pages=_i(lc.get("pages_checked")) if local_ok else None,unreadable_pages=_i(cv.get("pages_unreadable")),
            ai_status="complete" if ai_ok else ("partial" if cv else "legacy"),ai_chunks_done=_i(cv.get("chunks_done")),ai_chunks_total=_i(cv.get("chunks_total")),
            local_facts=len(rec.get("local_facts") or []) if local_ok else 0,ai_facts=len(rec.get("facts") or []))
        return local_ok
    for url, rec in (gsrc if isinstance(gsrc, dict) else {}).items():
        f = rec.get("file") if isinstance(rec, dict) else None; m = PDF.fullmatch(f) if isinstance(f, str) else None
        if m: add_doc(m[1], "pdf", status="downloaded")
    for src, key, label, pages in ((analysis, "evidence", "guide_analysis", True), (hres, "facts", "guide_hermes", False)):
        for f, rec in (src if isinstance(src, dict) else {}).items():
            m = PDF.fullmatch(f) if isinstance(f, str) else None
            if not m or not isinstance(rec, dict): continue
            kw = dict(total_pages=_i(rec.get("pages")), method=_s(rec.get("method"))) if pages else dict(method=_s(rec.get("method")))
            if pages: kw["status"] = "analyzed" if rec.get("evidence") else "downloaded"
            d = add_doc(m[1], "pdf", **kw)
            for x in rec.get(key) or []:
                if isinstance(x, dict): add_ev(d, None, x.get("topic"), x.get("page"), x.get("text"), label)
            if not pages and coverage(d,rec):
                for x in rec.get("local_facts") or []:
                    if isinstance(x,dict): add_ev(d,None,x.get("topic"),x.get("page"),x.get("text"),"guide_local")
    for uid, rec in (index if isinstance(index, dict) else {}).items():
        if not isinstance(rec, dict): continue
        url = rec.get("url"); f = (gsrc.get(url) or {}).get("file") if isinstance(gsrc, dict) and isinstance(url, str) and isinstance(gsrc.get(url), dict) else None; m = PDF.fullmatch(f) if isinstance(f, str) else None
        d = add_doc(m[1], "pdf", total_pages=_i(rec.get("pages")), method=_s(rec.get("method")), status=_s(rec.get("status"))) if m else None
        if uid in post_ids and d: links[(uid, d, "guide")] = dict(post_id=uid, digest=d, role="guide", url=_s(url), status=_s(rec.get("status")), body_hash=None, verified=None)
        for x in rec.get("evidence") or []:
            if isinstance(x, dict): add_ev(d, uid, x.get("topic"), x.get("page"), x.get("text"), "guide_index")
        if uid in post_ids:
            for link in rec.get("sources",[url]):
                for variant in (gsrc.get(link) or {}).get("variants",[]):
                    m2=PDF.fullmatch(variant)
                    if m2 and m2[1] in docs:
                        links[(uid,m2[1],"variant")]=dict(post_id=uid,digest=m2[1],role="variant",url=link,status="version-review",body_hash=None,verified=None)
                match=PDF.fullmatch((gsrc.get(link) or {}).get("file") or "")
                if match and match[1] in docs:
                    links.setdefault((uid,match[1],"guide"),dict(post_id=uid,digest=match[1],role="guide",url=link,status="downloaded",body_hash=None,verified=None))
    by_document={}
    for (uid,key,role) in links:
        if role=="guide": by_document.setdefault(key,set()).add(uid)
    for eid, row in ev.items():
        if row["source"] in ("guide_hermes","guide_analysis","guide_local"):
            for uid in by_document.get(row["document_digest"],()):
                pe.add((uid,eid))
    poster_posts = {}
    for uid, rec in (posters if isinstance(posters, dict) else {}).items():
        if not isinstance(rec, dict): continue
        meta = rec.get("meta") if isinstance(rec.get("meta"), dict) else {}; d = meta.get("sha256")
        if not isinstance(d, str) or not DIGEST.fullmatch(d): continue
        add_doc(d, "poster", total_pages=1, status=_s(meta.get("status")) or "unknown")
        if uid in post_ids: links[(uid, d, "poster")] = dict(post_id=uid, digest=d, role="poster", url=None, status=_s(meta.get("status")), body_hash=_s(rec.get("body")), verified=1 if meta.get("status") == "local_verified" else 0); poster_posts.setdefault(d, []).append(uid)
    for d, rec in (pev if isinstance(pev, dict) else {}).items():
        if not isinstance(d, str) or not DIGEST.fullmatch(d) or not isinstance(rec, dict): continue
        add_doc(d, "poster")
        for x in rec.get("facts") or []:
            if isinstance(x, dict): add_ev(d, None, x.get("topic"), x.get("page"), x.get("text"), "poster_evidence")
        if coverage(d,rec):
            for x in rec.get("local_facts") or []:
                if isinstance(x,dict): add_ev(d,None,x.get("topic"),x.get("page"),x.get("text"),"poster_local")
    for eid, e in ev.items():
        d = e["document_digest"]
        if d and len(poster_posts.get(d, [])) == 1: pe.add((poster_posts[d][0], eid))
    for row in _vision(root):
        d, kind = row.get("digest"), row.get("kind")
        if not isinstance(d, str) or not DIGEST.fullmatch(d) or kind not in ("pdf", "poster"): continue
        total, done = _i(row.get("total")), _i(row.get("done")); status = "complete" if total and done == total else ("partial" if done else "pending")
        add_doc(d, kind, total_pages=total, done_pages=done, updated_at=str(row["updated"]) if row.get("updated") is not None else None); cur = docs[d]
        if status == "complete" or not cur.get("status"): cur["status"] = status
        if kind == "pdf" and cur.get("method") is None and status == "complete": cur["method"] = "vision"
    web_ids = {}
    def wid(i, **flags):
        if not isinstance(i, str) or not i: return
        r = web_ids.setdefault(i, dict(id=i, in_items=0, in_history=0, known=0))
        for k, v in flags.items(): r[k] = max(r[k], int(v))
    items_rows = {}
    for it in items:
        if not isinstance(it, dict) or not isinstance(it.get("id"), str) or not it["id"]: continue
        i = it["id"]; wid(i, in_items=1, known=1); row = {"id": i, **{col: fn(it.get(key)) for col, key, fn in ITEM_FIELDS}}
        if row["latest_id"]: wid(row["latest_id"])
        items_rows[i] = row
    schedule_rows={}
    for it in items:
        if not isinstance(it,dict) or it.get("id") not in items_rows:continue
        for event in it.get("events") or []:
            if not isinstance(event,dict) or not isinstance(event.get("kind"),str) or not isinstance(event.get("date"),str):continue
            row=dict(team_id=it["id"],kind=event["kind"],date=event["date"],end_date=_s(event.get("endDate")),at=_s(event.get("at")),timezone=_s(event.get("timezone")),source=_s(event.get("source")),revised=int(bool(event.get("revised"))))
            k=digest("schedule",*row.values())[:32];schedule_rows[k]=dict(event_id=k,**row)
    event_rows = {}
    for h in history:
        if not isinstance(h, dict) or not isinstance(h.get("id"), str) or not h["id"]: continue
        i, latest = h["id"], _s(h.get("latestId")); wid(i, in_history=1, known=1)
        if latest: wid(latest)
        eid = digest("history", i, latest or "", h.get("publishedAt") or "")[:32]; event_rows[eid] = dict(event_id=eid, post_id=i, latest_id=latest, published_at=_s(h.get("publishedAt")), deadline=_s(h.get("deadline")), title=_s(h.get("title")), province=_s(h.get("province")), kind_label=_s(h.get("kindLabel")))
    alias_rows = {}
    for a, c in (aliases_in if isinstance(aliases_in, dict) else {}).items():
        if isinstance(a, str) and a and isinstance(c, str) and c: wid(a); wid(c); alias_rows[a] = dict(alias_id=a, canonical_id=c, source="web_aliases")
    for h in event_rows.values():
        if h["latest_id"] and h["post_id"] != h["latest_id"] and h["post_id"] not in alias_rows: wid(h["post_id"]); wid(h["latest_id"]); alias_rows[h["post_id"]] = dict(alias_id=h["post_id"], canonical_id=h["latest_id"], source="history")
    groups, members = {}, set()
    for gid, mid, rep in [(r["latest_id"] or r["id"], r["id"], r["repeat_count"]) for r in items_rows.values()] + [(h["latest_id"] or h["post_id"], h["post_id"], None) for h in event_rows.values()]:
        groups.setdefault(gid, dict(group_id=gid, repeat_count=rep)); members.add((gid, mid))
    counts = {g: sum(1 for x, _ in members if x == g) for g, _ in members}
    for gid, g in groups.items():
        if g["repeat_count"] is None: g["repeat_count"] = counts.get(gid)
    for a in alias_rows.values():
        if a["canonical_id"] in groups: members.add((a["canonical_id"], a["alias_id"]))
    out = root / "data/consolidated.sqlite"; out.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix=".consolidated.", suffix=".tmp", dir=str(out.parent)); os.close(fd); con = None
    try:
        con = sqlite3.connect(tmp); con.execute("PRAGMA foreign_keys=ON"); con.executescript(SCHEMA)
        with con:
            con.executemany("INSERT INTO meta VALUES(?,?)", [("schema_version", str(SCHEMA_VERSION)), ("generated_at", datetime.now(timezone.utc).isoformat()), ("web_generated_at", str(data.get("generatedAt") or ""))])
            con.executemany("INSERT INTO sources VALUES(:source_key,:channel_url,:last_success,:coverage)", [dict(r, coverage=r.get("coverage") or "unknown") for r in srcs])
            con.executemany("INSERT INTO posts VALUES(:post_id,:source_key,:external_id,:current_revision_hash,:first_seen,:last_seen)", post_rows.values())
            con.executemany("INSERT INTO revisions VALUES(:revision_id,:post_id,:source_key,:external_id,:revision_hash,:published_at,:source_url,:provenance,:received_at,:withdrawn,:is_current)", rev_rows.values())
            con.executemany("INSERT INTO documents VALUES(:digest,:kind,:total_pages,:done_pages,:method,:status,:updated_at)", docs.values())
            con.executemany("INSERT INTO document_processing VALUES(:digest,:source_hash,:local_status,:local_pages,:unreadable_pages,:ai_status,:ai_chunks_done,:ai_chunks_total,:local_facts,:ai_facts)", processing.values())
            con.executemany("INSERT INTO post_documents VALUES(:post_id,:digest,:role,:url,:status,:body_hash,:verified)", links.values())
            con.executemany("INSERT INTO evidence VALUES(:evidence_id,:document_digest,:topic,:page,:text,:source)", ev.values())
            con.executemany("INSERT INTO post_evidence VALUES(?,?)", sorted(pe))
            con.executemany("INSERT INTO revision_events VALUES(:event_id,:revision_id,:post_id,:kind,:occurred_at)", rev_events.values())
            con.executemany("INSERT INTO web_ids VALUES(:id,:in_items,:in_history,:known)", web_ids.values())
            con.executemany("INSERT INTO web_items VALUES(:id,:latest_id,:repeat_count,:title,:location,:period,:year,:kind,:kind_label,:deadline,:status,:published_at,:province,:region,:has_link,:apply_url,:guide_url,:guide_method,:guide_pages,:guide_analyzed,:hermes,:programs,:excluded_programs,:clusters,:all_programs,:topics)", items_rows.values())
            con.executemany("INSERT INTO schedule_events VALUES(:event_id,:team_id,:kind,:date,:end_date,:at,:timezone,:source,:revised)",schedule_rows.values())
            con.executemany("INSERT INTO events VALUES(:event_id,:post_id,:latest_id,:published_at,:deadline,:title,:province,:kind_label)", event_rows.values())
            con.executemany("INSERT INTO aliases VALUES(:alias_id,:canonical_id,:source)", alias_rows.values())
            con.executemany("INSERT INTO groups VALUES(:group_id,:repeat_count)", groups.values())
            con.executemany("INSERT INTO group_members VALUES(?,?)", sorted(members))
            checks = [("sources", len(srcs), "sources"), ("posts", len(post_rows), "posts"), ("revisions", len(rev_rows), "revisions"), ("documents", len(docs), "documents"), ("document_processing", len(processing), "document_processing"), ("schedule_events", len(schedule_rows), "schedule_events"), ("post_documents", len(links), "post_documents"), ("evidence", len(ev), "evidence"), ("post_evidence", len(pe), "post_evidence"), ("revision_events", len(rev_events), "revision_events"), ("web_ids", len(web_ids), "web_ids"), ("web_items", len(items_rows), "web_items"), ("events", len(event_rows), "events"), ("aliases", len(alias_rows), "aliases"), ("groups", len(groups), "groups"), ("group_members", len(members), "group_members")]
            for metric, expected, table in checks:
                actual = con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]; con.execute("INSERT INTO reconciliation VALUES(?,?,?,?)", (metric, expected, actual, int(expected == actual)))
            bad = con.execute("SELECT metric,expected,actual FROM reconciliation WHERE ok=0").fetchall()
            if bad: raise ValueError(f"reconciliation mismatch: {bad}")
            fk = con.execute("PRAGMA foreign_key_check").fetchall()
            if fk: raise ValueError(f"foreign_key_check failed: {fk[:3]}")
            qc = con.execute("PRAGMA quick_check").fetchall()
            if qc != [("ok",)]: raise ValueError(f"quick_check failed: {qc[:3]}")
            con.execute("INSERT INTO meta VALUES('foreign_key_check','ok')"); con.execute("INSERT INTO meta VALUES('quick_check','ok')")
        con.close(); os.chmod(tmp, 0o600); os.replace(tmp, out)
    except BaseException:
        if con is not None:
            try: con.close()
            except Exception: pass
        for p in (tmp, tmp + "-journal", tmp + "-wal", tmp + "-shm"):
            if os.path.exists(p): os.unlink(p)
        raise
    return dict(output=str(out), posts=len(post_rows), revisions=len(rev_rows), documents=len(docs), evidence=len(ev), events=len(event_rows), aliases=len(alias_rows), groups=len(groups), web_items=len(items_rows), document_processing=len(processing), schedule_events=len(schedule_rows), checks="ok")

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("--root", required=True, type=Path); ap.add_argument("--web", required=True, type=Path)
    args = ap.parse_args(argv); os.umask(0o077); print(json.dumps(build(args.root, args.web), sort_keys=True)); return 0

if __name__ == "__main__": raise SystemExit(main())

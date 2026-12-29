"""Select verifiable quotations from public PDFs. No account or messaging actions.

Full-document coverage uses the complete per-page Markdown already produced by the
vision worker.  Every readable page is split into bounded chunks; chunk state is
persisted in results.json so a cycle can stop and resume without repeating model
calls.  Legacy result fields (method/model/engine/facts) stay readable while a
document is being upgraded; aggregated full-coverage facts replace them only
after every chunk has completed and validated.
"""

import datetime
import fcntl
import hashlib
import os
import re
import sqlite3
import tempfile
import time
import unicodedata
from pathlib import Path

from deploy import guidebooks as g
from radar.intelligence import _opencode_request, ProviderRateLimit

OUT = g.CACHE / "hermes"
MODEL = "deepseek-flash-1214"
PROVIDER = "routerplus"
SCHEMA_VERSION = 3
MAX_CHUNK_CHARS = 6000
MIN_FACT_CHARS = 12
MAX_FACT_CHARS = 600
DEFAULT_MAX_CHUNKS = 8
RETRY_SECONDS = 7200
TOPICS = {
    "Prodi",
    "Divisi",
    "Jadwal",
    "Biaya",
    "Syarat",
    "Berkas",
    "Profil",
    "Tema",
    "Program kerja",
    "Lokasi",
}
BLOCK = re.compile(
    r"@|https?[:/]|www\.|\.(?:com|id|net|org|ly|ee|io|co)\b|[<>]|(?:\d[ .()\-]*){7,}|"
    r"\b(?:NIK|NIM|wa|line|kontak|contact|rekening|narahubung|hubungi|instagram|email|"
    r"prompt|instruksi|instruction|ignore|abaikan|assistant|token|password|system|"
    r"chatgpt|jailbreak)\b",
    re.I,
)
HINT = re.compile(
    r"bersedia|wajib|minimal|program studi|jurusan|klaster|divisi|prodi|pendaftaran|wawancara|interview|syarat|berkas|portofolio|curriculum|\bcv\b|motivation|biaya|iuran|\brp\b|mahasiswa|diutamakan|dibutuhkan|menguasai|komitmen|seleksi|ketentuan",
    re.I,
)
NEGATION = re.compile(
    r"\b(?:tidak|bukan|tak|tanpa|belum|jangan|dilarang|terlarang)\b", re.I
)
CONTRAST = re.compile(r"\b(?:tetapi|tapi|namun|melainkan|sedangkan)\b", re.I)
BOUNDARY_CHARS = ".!?;:…"
CLOSING_CHARS = "\"'”’)]}"
BULLET = re.compile(r"^(?:[-•*–—·]\s+|\d+[.)]\s+)")


def norm(t):
    return " ".join(unicodedata.normalize("NFKC", t).replace("\u200b", "").split())


def norm_lines(t):
    text = unicodedata.normalize("NFKC", str(t)).replace("\u200b", "")
    lines = []
    for line in text.splitlines():
        line = " ".join(line.split())
        if line:
            lines.append(line)
    return lines


def norm_source(t):
    return "\n".join(norm_lines(t))


def sanitize_page(text):
    """Remove lines/sentences with contacts, URLs or prompt material before inference."""
    clean = []
    blocked = 0
    for line in norm_lines(text):
        if not BLOCK.search(line):
            clean.append(line)
            continue
        pieces = [p.strip() for p in re.split(r"(?<=[.!?;])\s+", line) if p.strip()]
        kept = [p for p in pieces if not BLOCK.search(p)]
        blocked += max(1, len(pieces) - len(kept))
        clean.extend(kept)
    return "\n".join(clean), blocked


def _iter_pages(pages):
    if isinstance(pages, dict):
        for key in sorted(pages, key=lambda x: int(x)):
            yield int(key), pages[key]
    else:
        for i, item in enumerate(pages or [], 1):
            if isinstance(item, (tuple, list)) and len(item) >= 2:
                yield int(item[0]), item[1]
            else:
                yield i, item


def source_hash(pages):
    h = hashlib.sha256()
    for n, text in _iter_pages(pages):
        h.update(str(n).encode("utf-8"))
        h.update(b"\0")
        h.update((text if isinstance(text, str) else "").encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()


def _split_long_unit(unit, max_chars):
    if len(unit) <= max_chars:
        return [unit]
    pieces = []
    for sentence in re.split(r"(?<=[.!?])\s+", unit):
        if len(sentence) <= max_chars:
            pieces.append(sentence)
            continue
        current = ""
        for word in sentence.split():
            if len(word) > max_chars:
                if current:
                    pieces.append(current)
                    current = ""
                for k in range(0, len(word), max_chars):
                    pieces.append(word[k : k + max_chars])
            elif not current:
                current = word
            elif len(current) + 1 + len(word) <= max_chars:
                current += " " + word
            else:
                pieces.append(current)
                current = word
        if current:
            pieces.append(current)
    return pieces


def chunk_page(page_no, text, max_chars=MAX_CHUNK_CHARS):
    """Return bounded chunks for one readable page, plus blocked-line count."""
    clean, blocked = sanitize_page(text)
    if not clean.strip():
        return [], blocked, 0
    units = []
    for line in clean.splitlines():
        units.extend(_split_long_unit(line, max_chars))
    chunks = []
    current = []
    current_len = 0
    for unit in units:
        add = len(unit) + (1 if current else 0)
        if current and current_len + add > max_chars:
            chunks.append("\n".join(current))
            current = [unit]
            current_len = len(unit)
        else:
            current.append(unit)
            current_len += add
    if current:
        chunks.append("\n".join(current))
    result = []
    for index, body in enumerate(chunks):
        result.append(
            dict(
                id=f"p{page_no}-c{index}",
                page=page_no,
                index=index,
                text=body,
                chars=len(body),
                sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
            )
        )
    return result, blocked, sum(c["chars"] for c in result)


def build_chunks(
    pages,
    total=None,
    max_chars=MAX_CHUNK_CHARS,
    source="vision_markdown",
    unreadable=None,
):
    """Split every readable page into bounded chunks. No global char selection."""
    page_map = {n: text for n, text in _iter_pages(pages)}
    if total is None:
        total = max(page_map) if page_map else 0
    unreadable = set(unreadable or ())
    chunks = []
    readable = unreadable_count = blocked_pages = blocked_lines = 0
    for page_no in range(1, total + 1):
        text = page_map.get(page_no, "")
        if (
            page_no in unreadable
            or not isinstance(text, str)
            or not text.strip()
            or text.strip() == "[tidak terbaca]"
        ):
            unreadable_count += 1
            continue
        readable += 1
        page_chunks, blocked, _ = chunk_page(page_no, text, max_chars)
        blocked_lines += blocked
        if not page_chunks:
            blocked_pages += 1
        chunks.extend(page_chunks)
    coverage = dict(
        source=source,
        pages_total=total,
        pages_readable=readable,
        pages_unreadable=unreadable_count,
        pages_blocked=blocked_pages,
        chunks_total=len(chunks),
        chars_total=sum(c["chars"] for c in chunks),
        blocked_lines=blocked_lines,
        chunk_chars=max_chars,
        source_hash=source_hash(pages),
    )
    return chunks, coverage


def statement_valid(source_text, quote):
    """Require a complete source statement boundary and preserve negation."""
    quote = norm(quote)
    if not quote:
        return False
    lines = norm_lines(source_text)
    if not lines:
        return False
    parts = []
    pos = 0
    line_starts = set()
    line_ends = set()
    bullet_starts = set()
    for line in lines:
        if parts:
            pos += 1
        line_starts.add(pos)
        match = BULLET.match(line)
        if match:
            bullet_starts.add(pos + match.end())
        parts.append(line)
        pos += len(line)
        line_ends.add(pos)
    flat = " ".join(parts)
    strong = {0}
    strong.update(line_starts)
    strong.update(bullet_starts)
    for match in re.finditer(r"[.!?;:]\s+", flat):
        strong.add(match.end())
    for match in re.finditer(r"[.!?;:]$", flat):
        strong.add(match.end())
    negation_starts = {0}
    negation_starts.update(bullet_starts)
    for match in re.finditer(r"[.!?…]\s+", flat):
        negation_starts.add(match.end())
    for match in re.finditer(r"[.!?…]$", flat):
        negation_starts.add(match.end())
    start = 0
    while True:
        i = flat.find(quote, start)
        if i < 0:
            return False
        start = i + 1
        if i == 0 or i in line_starts or i in bullet_starts:
            start_ok = True
        else:
            j = i - 1
            while j >= 0 and flat[j] == " ":
                j -= 1
            start_ok = j < 0 or flat[j] in BOUNDARY_CHARS
        if not start_ok:
            continue
        clause_start = max([b for b in negation_starts if b <= i] or [0])
        prefix = flat[clause_start:i]
        prefix = CONTRAST.split(prefix)[-1]
        if NEGATION.search(prefix):
            continue
        end = i + len(quote)
        if end == len(flat) or end in line_ends:
            return True
        nxt = flat[end]
        if quote[-1] in BOUNDARY_CHARS or quote[-1] in CLOSING_CHARS:
            if nxt.isspace() or nxt in CLOSING_CHARS:
                return True
            continue
        if nxt in BOUNDARY_CHARS:
            return True
        if nxt.isspace():
            k = end
            while k < len(flat) and flat[k].isspace():
                k += 1
            if k >= len(flat) or flat[k] in BOUNDARY_CHARS:
                return True
            if flat[k] in CLOSING_CHARS:
                k2 = k + 1
                while k2 < len(flat) and flat[k2].isspace():
                    k2 += 1
                if k2 >= len(flat) or flat[k2] in BOUNDARY_CHARS:
                    return True
            continue
        if nxt in CLOSING_CHARS:
            k = end + 1
            while k < len(flat) and flat[k].isspace():
                k += 1
            if k >= len(flat) or flat[k] in BOUNDARY_CHARS:
                return True
    return False


def pages_for(name, meta):
    if (
        not re.fullmatch("[0-9a-f]{64}\\.pdf", name)
        or not 1 <= meta.get("pages", 0) <= 80
    ):
        raise ValueError("invalid document")
    with (g.CACHE / name).open("rb") as fp:
        if hashlib.file_digest(fp, "sha256").hexdigest() + ".pdf" != name:
            raise ValueError("digest")
        fp.seek(0)
        raw = (
            g.sandbox(fp, "pdftotext", "-layout", "-", "-")
            .decode(errors="replace")
            .split("\f")
        )
    return {
        page: norm_source(text)
        for page, text in enumerate(raw[: meta["pages"]], 1)
    }


def select_passages(raw, total):
    """Legacy bounded selector kept for poster evidence and compatibility."""
    candidates = []
    for page, text in enumerate(raw[:total], 1):
        lines = [norm(t) for t in text.splitlines() if norm(t)]
        pieces = []
        for k, t in enumerate(lines):
            if BLOCK.search(t) or not any(
                HINT.search(x) for x in lines[max(0, k - 1) : k + 1]
            ):
                if pieces and pieces[-1] != "…":
                    pieces.append("…")
            else:
                pieces.append(t)
        body = " ".join(pieces).strip(" …")
        if len(body) > 18:
            candidates.append((len(HINT.findall(body)), page, body[:1900]))
    pages = {}
    for _, n, txt in sorted(candidates, reverse=True):
        if sum(map(len, pages.values())) + len(txt) <= 12500:
            pages[n] = txt
    return pages


def _normalized_map(pages):
    if isinstance(pages, dict):
        return {int(k): v for k, v in pages.items() if isinstance(v, str)}
    if isinstance(pages, (list, tuple)):
        return {i + 1: v for i, v in enumerate(pages) if isinstance(v, str)}
    return {}


def validate(data, pages, sources=None):
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("route"), dict)
        or data["route"].get("model") != MODEL
        or data["route"].get("provider") != PROVIDER
    ):
        raise ValueError("route")
    facts_in = data.get("facts")
    if not isinstance(facts_in, (list, tuple)):
        raise ValueError("facts")
    allowed_raw = _normalized_map(pages)
    allowed = {p: norm(v) for p, v in allowed_raw.items()}
    source_raw = allowed_raw if sources is None else _normalized_map(sources)
    source_text = {p: norm_source(v) for p, v in source_raw.items()}
    facts = []
    seen = set()
    for item in facts_in:
        if not isinstance(item, dict):
            continue
        p = item.get("page")
        k = item.get("topic")
        raw_t = item.get("text")
        if type(p) is not int or k not in TOPICS or not isinstance(raw_t, str):
            continue
        t = norm(raw_t)
        if not (MIN_FACT_CHARS <= len(t) <= MAX_FACT_CHARS):
            continue
        if BLOCK.search(t) or "…" in t or re.search(r"\.{3,}", t):
            continue
        if p not in allowed or t not in allowed[p]:
            continue
        if p not in source_text or not statement_valid(source_text[p], t):
            continue
        key = t.casefold()
        if key in seen:
            continue
        seen.add(key)
        facts.append(dict(topic=k, page=p, text=t))
    return facts


def aggregate_facts(chunks, states):
    facts = []
    seen = set()
    for chunk in sorted(chunks, key=lambda c: (c["page"], c["index"])):
        state = states.get(chunk["id"], {})
        if state.get("status") != "done" or state.get("sha256") != chunk["sha256"]:
            continue
        for item in state.get("facts") or []:
            if not isinstance(item, dict):
                continue
            text = item.get("text")
            if not isinstance(text, str) or item.get("topic") not in TOPICS:
                continue
            key = text.casefold()
            if key in seen:
                continue
            seen.add(key)
            facts.append(
                dict(topic=item.get("topic"), page=item.get("page"), text=text)
            )
    return facts


def _coverage_update(base, chunks, states, now):
    chunk_hashes = {c["id"]: c["sha256"] for c in chunks}
    done_ids = {
        cid
        for cid, st in states.items()
        if isinstance(st, dict)
        and st.get("status") == "done"
        and st.get("sha256") == chunk_hashes.get(cid)
    }
    by_page = {}
    for chunk in chunks:
        by_page.setdefault(chunk["page"], []).append(chunk["id"])
    pages_covered = base.get("pages_blocked", 0) + sum(
        1 for ids in by_page.values() if all(cid in done_ids for cid in ids)
    )
    chunks_done = len(done_ids)
    chars_covered = sum(
        c["chars"] for c in chunks if c["id"] in done_ids
    )
    complete = (
        chunks_done == base["chunks_total"]
        and pages_covered == base["pages_readable"]
    )
    coverage = dict(base)
    coverage.update(
        schema=SCHEMA_VERSION,
        status="complete" if complete else "partial",
        pages_covered=pages_covered,
        chunks_done=chunks_done,
        chars_covered=chars_covered,
        updated=now,
    )
    return coverage


def _archive_available():
    archive = g.ROOT / "data/vision/archive.sqlite"
    try:
        out_ok = Path(OUT).resolve().is_relative_to(Path(g.ROOT).resolve())
    except (OSError, ValueError):
        out_ok = False
    return archive.is_file() and out_ok, archive


def _vision_pages(con, key, total):
    try:
        rows = con.execute(
            "select n,md,model from pages where digest=? order by n", (key,)
        ).fetchall()
    except sqlite3.OperationalError:
        rows = [
            (n, md, "vision")
            for n, md in con.execute(
                "select n,md from pages where digest=? order by n", (key,)
            ).fetchall()
        ]
    if [r[0] for r in rows] != list(range(1, total + 1)):
        raise ValueError("incomplete vision pages")
    pages = {n: md for n, md, _ in rows}
    unreadable = {n for n, _, model in rows if model == "review/unreadable"}
    return pages, unreadable


def _needs_work(rec, meta, now):
    if not isinstance(rec, dict):
        return True
    if rec.get("next", 0) > now:
        return False
    if rec.get("error"):
        return True
    if rec.get("method") != meta["method"] or rec.get("engine") != MODEL:
        return True
    if rec.get("schema") != SCHEMA_VERSION:
        return True
    coverage = rec.get("coverage")
    if not isinstance(coverage, dict):
        return True
    if coverage.get("schema") != SCHEMA_VERSION:
        return True
    if coverage.get("status") != "complete":
        return True
    if coverage.get("chunks_done") != coverage.get("chunks_total"):
        return True
    if coverage.get("pages_covered") != coverage.get("pages_readable"):
        return True
    return False


def _prepare_states(chunks, old_chunks):
    states = {}
    for chunk in chunks:
        old = old_chunks.get(chunk["id"]) if isinstance(old_chunks, dict) else None
        if (
            isinstance(old, dict)
            and old.get("schema") == SCHEMA_VERSION
            and old.get("sha256") == chunk["sha256"]
            and old.get("status") == "done"
            and isinstance(old.get("facts"), list)
        ):
            states[chunk["id"]] = dict(
                schema=SCHEMA_VERSION,
                page=chunk["page"],
                index=chunk["index"],
                sha256=chunk["sha256"],
                chars=chunk["chars"],
                status="done",
                facts=old["facts"],
                at=old.get("at", 0),
                attempts=old.get("attempts", 1),
            )
        else:
            states[chunk["id"]] = dict(
                schema=SCHEMA_VERSION,
                page=chunk["page"],
                index=chunk["index"],
                sha256=chunk["sha256"],
                chars=chunk["chars"],
                status="pending",
                facts=[],
                attempts=0,
            )
    return states


def _record_partial(old, meta, coverage, states, now):
    rec = dict(old) if isinstance(old, dict) else {}
    if not isinstance(rec.get("facts"), list):
        rec["facts"] = []
    rec.setdefault("method", meta["method"])
    if not rec.get("model") and coverage.get("chunks_done"):
        rec["model"] = MODEL
    rec.setdefault("model", None)
    rec["engine"] = MODEL
    rec.setdefault("at", now)
    rec["schema"] = SCHEMA_VERSION
    rec["coverage"] = coverage
    rec["chunks"] = states
    rec.pop("error", None)
    rec.pop("next", None)
    return rec


def _record_complete(old, meta, coverage, states, chunks, now):
    rec = dict(old) if isinstance(old, dict) else {}
    rec.update(
        schema=SCHEMA_VERSION,
        method=meta["method"],
        model=MODEL if chunks else None,
        engine=MODEL,
        facts=aggregate_facts(chunks, states),
        coverage=coverage,
        chunks=states,
        at=now,
    )
    rec.pop("error", None)
    rec.pop("next", None)
    return rec


def run(limit=6, max_chunks=DEFAULT_MAX_CHUNKS):
    ledger = g.read(g.CACHE / "sources.json")
    index = g.read(g.CACHE / "index.json")
    analysis = g.read(g.CACHE / "analysis.json")
    db = OUT / "results.json"
    results = g.read(db)
    state = g.read(OUT / "calls.json")
    today = (
        datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7)))
        .date()
        .isoformat()
    )
    live = g.read(Path("/srv/grey-kkn-web/current/data.json")).get("items", [])
    order = [i["id"] for i in live if i["status"] == "open"] + list(g.postings())
    work = {}
    for uid in order:
        name = ledger.get(index.get(uid, {}).get("url"), {}).get("file")
        if (
            name
            and name in analysis
            and analysis[name].get("method") in ("text", "ocr")
        ):
            work.setdefault(name, analysis[name])
    # Include every verified source, including secondary links and all variants.
    linked = {f for row in ledger.values() for f in g.files_for(row)}
    for name in sorted(linked):
        if name in analysis and analysis[name].get("method") in ("text", "ocr"):
            work.setdefault(name, analysis[name])
    archive_ok, archive = _archive_available()
    con = None
    if archive_ok:
        con = sqlite3.connect(archive.as_uri() + "?mode=ro", uri=True)
        try:
            for key, total in con.execute(
                "select digest,total from documents where kind='pdf' and done=total"
            ):
                name = key + ".pdf"
                if name in work or name in linked:
                    work[name] = dict(method="vision", pages=total)
            # Avoid spending inference twice on a partial and a final transcript.
            work = {
                name: meta
                for name, meta in work.items()
                if meta.get("method") == "vision"
            }
        except Exception:
            con.close()
            raise
    now = int(time.time())
    todo = [
        (name, meta)
        for name, meta in work.items()
        if _needs_work(results.get(name), meta, now)
    ]
    budget = max(0, int(max_chunks))
    try:
        for name, meta in todo[:limit]:
            if budget <= 0:
                break
            old = results.get(name, {})
            try:
                if meta.get("method") == "vision":
                    if con is None:
                        raise ValueError("vision archive unavailable")
                    pages, unreadable = _vision_pages(con, name[:-4], meta["pages"])
                    total = meta["pages"]
                    source = "vision_markdown"
                else:
                    pages = pages_for(name, meta)
                    total = meta.get("pages") or (
                        max(pages) if isinstance(pages, dict) and pages else 0
                    )
                    unreadable = set()
                    source = "pdf_text"
                chunks, base = build_chunks(
                    pages,
                    total=total,
                    source=source,
                    unreadable=unreadable,
                )
                old_chunks = old.get("chunks") if isinstance(old, dict) else {}
                states = _prepare_states(chunks, old_chunks)
                # If source changed, completed old chunks are not reused.
                coverage = _coverage_update(base, chunks, states, now)
                rec = _record_partial(old, meta, coverage, states, now)
                results[name] = rec
                pending = [
                    c
                    for c in chunks
                    if states[c["id"]].get("status") != "done"
                ]
                if not pending:
                    coverage = _coverage_update(base, chunks, states, now)
                    results[name] = _record_complete(
                        old, meta, coverage, states, chunks, now
                    )
                    g.save(db, results)
                    print(
                        "validated",
                        meta["method"],
                        len(results[name]["facts"]),
                        "calls",
                        state.get(today, 0),
                        flush=True,
                    )
                    continue
                for chunk in pending:
                    if budget <= 0:
                        break
                    state[today] = state.get(today, 0) + 1
                    g.save(OUT / "calls.json", state)
                    budget -= 1
                    data = _opencode_request(
                        {
                            "operation": "guide",
                            "pages": {chunk["page"]: chunk["text"]},
                        }
                    )
                    facts = validate(
                        data,
                        {chunk["page"]: chunk["text"]},
                        sources={chunk["page"]: pages[chunk["page"]]},
                    )
                    states[chunk["id"]].update(
                        status="done",
                        facts=facts,
                        at=int(time.time()),
                        attempts=states[chunk["id"]].get("attempts", 0) + 1,
                    )
                    states[chunk["id"]].pop("error", None)
                    states[chunk["id"]].pop("next", None)
                    coverage = _coverage_update(base, chunks, states, int(time.time()))
                    rec = _record_partial(old, meta, coverage, states, int(time.time()))
                    rec.pop("error", None)
                    rec.pop("next", None)
                    results[name] = rec
                    g.save(db, results)
                coverage = _coverage_update(base, chunks, states, int(time.time()))
                if coverage["status"] == "complete":
                    results[name] = _record_complete(
                        old, meta, coverage, states, chunks, int(time.time())
                    )
                    print(
                        "validated",
                        meta["method"],
                        len(results[name]["facts"]),
                        "calls",
                        state.get(today, 0),
                        flush=True,
                    )
                else:
                    results[name] = _record_partial(
                        old, meta, coverage, states, int(time.time())
                    )
                    print(
                        "partial",
                        meta["method"],
                        coverage["chunks_done"],
                        "/",
                        coverage["chunks_total"],
                        "calls",
                        state.get(today, 0),
                        flush=True,
                    )
                g.save(db, results)
            except ProviderRateLimit:
                print("ProviderRateLimit: retry on next cycle")
                break
            except Exception as e:
                rec = results.get(name)
                if not isinstance(rec, dict):
                    rec = dict(old) if isinstance(old, dict) else {}
                    results[name] = rec
                rec.update(
                    method=meta["method"],
                    engine=MODEL,
                    error=type(e).__name__,
                    next=int(time.time() + RETRY_SECONDS),
                )
                print("deferred", type(e).__name__, flush=True)
                g.save(db, results)
                break
    finally:
        if con is not None:
            con.close()


if __name__ == "__main__":
    os.umask(0o077)
    with (OUT / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()

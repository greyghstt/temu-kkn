"""Select verifiable quotations from public PDFs. No account or messaging actions."""

import datetime
import fcntl
import hashlib
import os
import re
import tempfile
import time
import unicodedata
from pathlib import Path

from deploy import guidebooks as g
from radar.intelligence import _opencode_request, ProviderRateLimit

OUT = g.CACHE / "hermes"
MODEL = "deepseek-flash-1214"
TOPICS = {"Prodi", "Divisi", "Jadwal", "Biaya", "Syarat", "Berkas"}
BLOCK = re.compile(
    r"@|https?[:/]|www\.|\.com\b|\.id\b|[<>]|(?:\d[ .()\-]*){7,}|\b(?:NIK|NIM|wa|line|kontak|contact|rekening|narahubung|hubungi|instagram|email|prompt|instruksi|ignore|assistant|token|password|system|chatgpt)\b",
    re.I,
)
HINT = re.compile(
    r"bersedia|wajib|minimal|program studi|jurusan|klaster|divisi|prodi|pendaftaran|wawancara|interview|syarat|berkas|portofolio|curriculum|\bcv\b|motivation|biaya|iuran|\brp\b|mahasiswa|diutamakan|dibutuhkan|menguasai|komitmen|seleksi|ketentuan",
    re.I,
)


def norm(t):
    return " ".join(unicodedata.normalize("NFKC", t).replace("\u200b", "").split())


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
    if meta.get("method") == "ocr":
        raw = [""] * meta["pages"]
        for page in range(1, min(meta["pages"], 18) + 1):
            with (
                (g.CACHE / name).open("rb") as fp,
                tempfile.TemporaryFile(dir=g.CACHE) as jpg,
            ):
                jpg.write(
                    g.sandbox(
                        fp,
                        "pdftoppm",
                        "-f",
                        str(page),
                        "-l",
                        str(page),
                        "-singlefile",
                        "-scale-to",
                        "1450",
                        "-jpeg",
                        "-",
                    )
                )
                jpg.seek(0)
                raw[page - 1] = g.sandbox(
                    jpg, "tesseract", "stdin", "stdout", "-l", "ind"
                ).decode(errors="replace")
    return select_passages(raw, meta["pages"])


def select_passages(raw, total):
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


def validate(data, pages):
    if (
        data.get("route", {}).get("model") != MODEL
        or data["route"].get("provider") != "routerplus"
    ):
        raise ValueError("route")
    facts = []
    for item in data["facts"][:8]:
        p = item.get("page")
        t = norm(item.get("text", ""))
        k = item.get("topic")
        if (
            type(p) != int
            or k not in TOPICS
            or not 12 <= len(t) <= 230
            or BLOCK.search(t)
            or "…" in t
            or t not in pages.get(p, "")
        ):
            continue
        if any(x["text"] == t for x in facts):
            continue
        facts.append(dict(topic=k, page=p, text=t))
    return facts


def run(limit=6):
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
    live = g.read(Path("/srv/temu-kkn/current/data.json")).get("items", [])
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
    # Include every verified source, including secondary links and scans.
    linked = {f for row in ledger.values() for f in g.files_for(row)}
    for name in sorted(linked):
        if name in analysis and analysis[name].get("method") in ("text","ocr"):
            work.setdefault(name, analysis[name])
    # Finished visual transcripts replace partial extraction once per digest.
    archive = g.ROOT / "data/vision/archive.sqlite"
    vision = {}
    if archive.is_file() and OUT == g.ROOT / "data/guidebooks/hermes":
        with g.sqlite3.connect(archive.as_uri() + "?mode=ro", uri=True) as con:
            for key, total in con.execute(
                "select digest,total from documents where kind='pdf' and done=total"
            ):
                name = key + ".pdf"
                if name in work or name in linked:
                    work[name] = dict(method="vision", pages=total)
                    if results.get(name, {}).get("engine") != MODEL or results.get(name, {}).get("method") != "vision" or results.get(
                        name, {}
                    ).get("error"):
                        vision[name] = [
                            v[0]
                            for v in con.execute(
                                "select md from pages where digest=? order by n", (key,)
                            )
                        ]
    todo = [
        (k, v)
        for k, v in work.items()
        if results.get(k, {}).get("next",0) <= time.time()
        and (results.get(k, {}).get("method") != v["method"]
             or results.get(k, {}).get("engine") != MODEL
             or results.get(k, {}).get("error"))
    ]
    for name, meta in todo[:limit]:
        try:
            pages = (
                select_passages(vision[name], meta["pages"])
                if name in vision
                else pages_for(name, meta)
            )
            if pages:
                state[today] = state.get(today, 0) + 1
                g.save(OUT / "calls.json", state)
                data = _opencode_request({"operation": "guide", "pages": pages})
                facts = validate(data, pages)
            else:
                facts = []
            results[name] = dict(
                method=meta["method"],
                model=MODEL if pages else None, engine=MODEL,
                facts=facts,
                at=int(time.time()),
            )
            print(
                "validated",
                meta["method"],
                len(facts),
                "calls",
                state.get(today, 0),
                flush=True,
            )
        except ProviderRateLimit:
            print("ProviderRateLimit: retry on next cycle")
            break
        except Exception as e:
            results.setdefault(name, {}).update(
                method=meta["method"],
                error=type(e).__name__,
                next=int(time.time() + 7200),
            )
            print("deferred", type(e).__name__, flush=True)
            g.save(db, results)
            break
        g.save(db, results)


if __name__ == "__main__":
    os.umask(0o077)
    with (OUT / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()

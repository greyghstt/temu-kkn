"""Public channel inputs, private raw Markdown. One committed batch at a time."""

from deploy import guidebooks as g
from radar.local_ocr import transcribe
from radar.intelligence import ProviderRateLimit
from radar import media
import subprocess, multiprocessing
from concurrent.futures import ProcessPoolExecutor
import base64, os, sqlite3, hashlib, time, re, fcntl
from pathlib import Path

D = g.ROOT / "data/vision"


def connect(root):
    db = sqlite3.connect(root / "archive.sqlite", timeout=30)
    db.executescript("""
 CREATE VIRTUAL TABLE IF NOT EXISTS native USING fts5(digest UNINDEXED,n UNINDEXED,md);
 CREATE TABLE IF NOT EXISTS pages(digest TEXT, n INTEGER, md TEXT NOT NULL, model TEXT, PRIMARY KEY(digest,n));
 CREATE VIRTUAL TABLE IF NOT EXISTS lookup USING fts5(digest UNINDEXED,n UNINDEXED,md);
 CREATE TRIGGER IF NOT EXISTS addpage AFTER INSERT ON pages BEGIN INSERT INTO lookup VALUES(NEW.digest,NEW.n,NEW.md); END;
 CREATE TABLE IF NOT EXISTS documents(digest TEXT PRIMARY KEY,kind TEXT,total INTEGER,done INTEGER,updated INTEGER);
 CREATE TABLE IF NOT EXISTS pending_export(digest TEXT PRIMARY KEY);
 CREATE TABLE IF NOT EXISTS retry(digest TEXT PRIMARY KEY,reason TEXT,after INTEGER);
 """)
    return db


def check(resp, nums):
    rows = resp.get("pages", [])
    if [v.get("page") for v in rows] != nums:
        raise ValueError("missing page")
    for v in rows:
        if (
            type(v["page"]) != int
            or not isinstance(v.get("md"), str)
            or not v["md"].strip()
            or "\0" in v["md"]
        ):
            raise ValueError("bad Markdown")
    return [(v["page"], v["md"].strip()) for v in rows]


def sources():
    live = g.read(Path("/srv/temu-kkn/current/data.json")).get("items", [])
    guides = g.read(g.CACHE / "index.json")
    ledger = g.read(g.CACHE / "sources.json")
    analysis = g.read(g.CACHE / "analysis.json")
    posters = g.read(D / "posters.json")
    active = [i["id"] for i in live if i["status"] == "open"]
    records = g.current_rows()
    links = g.postings(records)
    ids = active + list(links)
    pdfs = {}
    for uid in ids:
        name = ledger.get(guides.get(uid, {}).get("url"), {}).get("file")
        total = analysis.get(name, {}).get("pages")
        if total and re.fullmatch("[0-9a-f]{64}\\.pdf", name):
            pdfs[name[:64]] = ("pdf", g.CACHE / name, total)
    for urls in links.values():
        for url in urls:
            for name in g.files_for(ledger.get(url, {})):
                total = analysis.get(name, {}).get("pages")
                if total and re.fullmatch(r"[0-9a-f]{64}\.pdf", name):
                    pdfs[name[:64]] = ("pdf", g.CACHE / name, total)
    images = {}
    current = {g.sha(i.encode())[:10]: g.sha(b.encode()) for i, b in records}
    for key in active + list(current):
        if (
            key not in posters
            or key not in current
            or current[key] != posters[key].get("body")
        ):
            continue
        m = posters[key]["meta"]
        if (
            m.get("status") == "local_verified"
            and re.fullmatch(r"[0-9a-f]{64}", m.get("sha256", ""))
            and m.get("filename") in (m["sha256"] + ".jpg", m["sha256"] + ".png")
        ):
            images[m["sha256"]] = ("poster", media.media_dir(g.DB) / m["filename"], 1)
    return pdfs, images


def commit(db, key, kind, total, rows, root=D, models=None):
    with db:
        for n, md in rows:
            db.execute(
                "INSERT INTO pages VALUES(?,?,?,?)", (key, n, md, (models or {}).get(n,"RapidOCR/latin-PP-OCRv5"))
            )
        docs = db.execute(
            "SELECT n,md FROM pages WHERE digest=? ORDER BY n", (key,)
        ).fetchall()
        db.execute(
            "REPLACE INTO documents VALUES(?,?,?,?,?)",
            (key, kind, total, len(docs), int(time.time())),
        )
        db.execute("DELETE FROM retry WHERE digest=?", (key,))
        db.execute("INSERT OR IGNORE INTO pending_export VALUES(?)", (key,))
    sync_exports(db, root)


def sync_exports(db, root=D):
    """SQLite is canonical. Export only after commit. Replay interrupted writes."""
    for key, kind, total in db.execute(
        "SELECT digest,kind,total FROM pending_export JOIN documents USING(digest)"
    ).fetchall():
        if not re.fullmatch("[0-9a-f]{64}", key) or kind not in ("pdf", "poster"):
            raise ValueError("invalid archive entry")
        docs = db.execute(
            "SELECT n,md FROM pages WHERE digest=? ORDER BY n", (key,)
        ).fetchall()
        if [n for n, _ in docs] != list(range(1, len(docs) + 1)) or len(docs) > total:
            raise ValueError("page order")
        folder = root / "markdown" / kind
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / (key + ".part")
        tmp.write_text(
            f"# {kind} · {len(docs)}/{total}\n\n"
            + "".join(f"## Halaman {n}\n\n{md}\n\n" for n, md in docs)
        )
        tmp.replace(folder / (key + ".md"))

        with db:
            db.execute("DELETE FROM pending_export WHERE digest=?", (key,))


def render_page(fp, n):
    """Bounded alternate renderer for slow vector-heavy pages."""
    for tool, scale in [("pdftoppm", 1650), ("pdftocairo", 1650)]:
        fp.seek(0)
        try:
            raw = g.sandbox(
                fp,
                tool,
                "-f",
                str(n),
                "-l",
                str(n),
                "-singlefile",
                "-scale-to",
                str(scale),
                "-jpeg",
                "-",
                *(["-"] if tool == "pdftocairo" else []),
            )
            if not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9"):
                raise ValueError("incomplete image")
            return raw
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            if tool == "pdftocairo":
                fp.seek(0)
                raw=g.sandbox(fp, "mutool","draw","-q","-F","png","-w","1650","-h","1650","-o","-","/proc/self/fd/0",str(n))
                if not raw.startswith(b"\x89PNG\r\n\x1a\n") or not raw.endswith(b"IEND\xaeB`\x82"):
                    raise ValueError("incomplete fallback PNG")
                return raw


def worker():
    with ProcessPoolExecutor(max_workers=2, mp_context=multiprocessing.get_context("spawn")) as pool:
        drain(pool)

def drain(pool):
    db = connect(D)
    sync_exports(db)
    cooldown = D / "local-retry.json"
    turn = 0
    until = time.monotonic() + 440
    while time.monotonic() < until:
        pdfs, images = sources()
        done = dict(db.execute("SELECT digest,done FROM documents"))
        retry = dict(db.execute("SELECT digest,after FROM retry"))
        jobs = {**images, **pdfs} if turn % 4 == 0 else {**pdfs, **images}
        todo = [
            k
            for k in jobs
            if done.get(k, 0) < jobs[k][2] and retry.get(k, 0) < time.time()
        ]
        if not todo:
            break
        key = todo[0]
        kind, path, total = jobs[key]
        try:
            if path.is_symlink() or (
                kind == "poster" and path.stat().st_size > media.MAX_BYTES
            ):
                raise ValueError("file")
            with path.open("rb") as f:
                if (
                    path.is_symlink()
                    or hashlib.file_digest(f, "sha256").hexdigest() != key
                ):
                    raise ValueError("digest")
                nums = list(
                    range(
                        done.get(key, 0) + 1,
                        min(total, done.get(key, 0) + (1 if key in retry else 9)) + 1,
                    )
                )
                encoded, models, pending = [], {}, {}
                for n in nums:
                    native = db.execute("SELECT md FROM native WHERE digest=? AND n=?", (key,n)).fetchone()
                    text = native[0] if native else ""
                    if kind == "pdf" and len(text.split()) >= 30 and "�" not in text and len(re.findall("[a-zA-Z]{3,}",text)) >= 24:
                        result = text
                        models[n] = "Poppler/native"
                    else:
                        f.seek(0)
                        raw = render_page(f, n) if kind == "pdf" else f.read()
                        pending[n] = (pool.submit(transcribe, raw), text)
                        continue
                    encoded.append(dict(page=n, md=result))
                for n, (future, text) in pending.items():
                        result = future.result()
                        if not result and text.strip():
                            result = text
                            models[n] = "Poppler/native"
                        if not result:
                            models[n] = "review/unreadable"
                        encoded.append(dict(page=n, md=result or "[tidak terbaca]"))
                encoded.sort(key=lambda row: row["page"])
            rows = check({"pages":encoded}, nums)
            commit(db, key, kind, total, rows, models=models)
            print(kind, len(rows), "pages", nums[-1], total, flush=True)
        except ProviderRateLimit:
            g.save(cooldown, dict(after=int(time.time() + 1800)))
            print("ProviderRateLimit: resume in 30 minutes")
            break
        except Exception as exc:
            with db:
                db.execute(
                    "REPLACE INTO retry VALUES(?,?,?)",
                    (key, type(exc).__name__, time.time() + 1800),
                )
            print("deferred", type(exc).__name__, flush=True)
            if isinstance(exc, (RuntimeError, TimeoutError)):
                break
        turn += 1


if __name__ == "__main__":
    os.umask(0o077)
    with (D / "worker.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        worker()

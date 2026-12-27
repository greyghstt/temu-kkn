"""Private provisional text for every readable page while vision runs."""

from deploy.vision_archive import D, connect
from deploy import guidebooks as g
import hashlib, fcntl, os


def run():
    db = connect(D)
    db.executescript("""CREATE VIRTUAL TABLE IF NOT EXISTS native USING fts5(digest UNINDEXED,n UNINDEXED,md);
 CREATE VIEW IF NOT EXISTS best AS SELECT digest,n,md,model FROM pages UNION ALL
 SELECT digest,n,md,'Poppler' FROM native t WHERE NOT EXISTS(SELECT 1 FROM pages p WHERE p.digest=t.digest AND p.n=t.n);""")
    dest = D / "markdown" / "native"
    dest.mkdir(exist_ok=True, parents=True)
    for file, meta in g.read(g.CACHE / "analysis.json").items():
        n = meta.get("pages")
        if not n or not g.re.fullmatch("[a-f0-9]{64}\\.pdf", file):
            continue
        key = file[:-4]
        if (
            db.execute("SELECT count(*) FROM native WHERE digest=?", (key,)).fetchone()[
                0
            ]
            == n
        ):
            continue
        try:
            with (g.CACHE / file).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != key:
                    continue
                f.seek(0)
                raw = (
                    g.sandbox(f, "pdftotext", "-layout", "-", "-")
                    .decode(errors="replace")
                    .split("\f")
                )
            if len(raw) < n:
                continue
            with db:
                db.executemany(
                    "INSERT INTO native VALUES(?,?,?)",
                    [(key, i + 1, t.strip()) for i, t in enumerate(raw[:n])],
                )
                tmp = dest / (key + ".part")
                tmp.write_text(
                    "# Teks PDF sementara\n\n"
                    + "\n\n".join(
                        f"## Halaman {i + 1}\n\n{t.strip() or '[menunggu Vision]'}"
                        for i, t in enumerate(raw[:n])
                    )
                )
                tmp.replace(dest / (key + ".md"))
        except Exception as e:
            print(type(e).__name__)
    print(
        db.execute(
            "SELECT count(distinct digest),count(*),sum(length(md)>0) FROM native"
        ).fetchone()
    )


if __name__ == "__main__":
    os.umask(0o077)
    with (D / "native.lock").open("a") as f:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()

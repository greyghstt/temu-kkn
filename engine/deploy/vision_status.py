"""Coverage only. No raw URLs or text."""

import sqlite3, json
from deploy.vision_archive import D, sources, g
from collections import Counter


def report():
    pdf, images = sources()
    with sqlite3.connect((D / "archive.sqlite").as_uri() + "?mode=ro", uri=True) as db:
        done = dict(db.execute("select digest,done from documents"))
        print(
            json.dumps(
                dict(
                    sqlite=db.execute("pragma quick_check").fetchone()[0],
                    pdf=len(pdf),
                    pages=sum(v[2] for v in pdf.values()),
                    page_methods=dict(db.execute("select model,count(*) from pages group by model")),
                    indexed_pages=sum(done.get(k, 0) for k in pdf),
                    indexed_pdf=sum(done.get(k) == v[2] for k, v in pdf.items()),
                    native_pages=db.execute(
                        "select count(*) from native where length(md)>0"
                    ).fetchone()[0],
                    poster_records=len(g.read(D / "posters.json")),
                    poster_images=len(images),
                    indexed_posters=sum(k in done for k in images),
                    retry=db.execute("select count(*) from retry").fetchone()[0],
                    guide_posts=Counter(
                        x["status"] for x in g.read(g.CACHE / "index.json").values()
                    ),
                ),
                indent=2,
            )
        )


if __name__ == "__main__":
    report()

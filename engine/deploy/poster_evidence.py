"""Select quoted evidence from bound, private visual transcripts."""

import os, fcntl, time
from deploy.vision_archive import connect, D, g
from deploy.guide_hermes import validate, select_passages, MODEL, _opencode_request


def run():
    db = connect(D)
    out = D / "evidence.json"
    results = g.read(out)
    until = time.monotonic() + 180
    for digest, md in list(
        db.execute(
            "SELECT digest,md FROM pages JOIN documents USING(digest) WHERE kind='poster' ORDER BY updated DESC"
        )
    ):
        old = results.get(digest, {})
        if old.get("model") == MODEL or old.get("retry", 0) > time.time():
            continue
        if time.monotonic() > until:
            break
        try:
            pages = select_passages([md], 1)
            facts = (
                validate(_opencode_request({"operation": "guide", "pages": pages}), pages)
                if pages
                else []
            )
            results[digest] = dict(model=MODEL, facts=facts)
            print("poster facts", len(facts), flush=True)
        except Exception as exc:
            results[digest] = dict(
                error=type(exc).__name__, retry=int(time.time() + 1800)
            )
            g.save(out, results)
            break
        g.save(out, results)


if __name__ == "__main__":
    os.umask(0o077)
    with (D / "poster-evidence.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()

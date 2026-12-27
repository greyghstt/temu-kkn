"""Mirror bound public channel posters without reposting or touching the outbox."""

from deploy import guidebooks as g
from radar.collector import Waha
from radar import media
import os, fcntl, urllib.parse, time

D = g.ROOT / "data/vision"


def run():
    cfg = g.read(g.ROOT / "config/local.json")
    if (
        cfg["source_key"] != g.SOURCE
        or cfg["channel_url"] != "https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D"
    ):
        raise ValueError("binding")
    cfg["download_posters"] = True
    w = Waha(cfg)
    w.verify_binding()
    path = (
        "/api/"
        + w.session
        + "/channels/"
        + urllib.parse.quote(cfg["channel_url"].split("/")[-1], safe="")
        + "/messages/preview"
    )
    index = D / "posters.json"
    ledger = g.read(index)
    active = dict(g.current_rows())
    for amount in (
        [60, 12]
        if (D / "full-preview.done").exists()
        and time.time() - (D / "full-preview.done").stat().st_mtime < 7 * 86400
        else [min(len(active), 950), 500, 300, 60, 12]
    ):
        try:
            rows = w._get(
                path,
                {"limit": amount, "downloadMedia": "true"},
                timeout=135 if amount > 300 else 15,
            )
            break
        except (TimeoutError, ValueError, OSError):
            if amount == 12:
                raise
    print("preview", len(rows), flush=True)
    for r in rows:
        msg = r.get("message")
        if not msg or msg.get("from") != w.cid:
            continue
        if msg.get("id") not in active or active[msg["id"]] != (msg.get("body") or ""):
            continue
        try:
            item = w.message(msg)
        except ValueError:
            continue
        m = msg.get("media") or {}
        if not m.get("url") or m.get("mimetype") not in ("image/jpeg", "image/png"):
            continue
        key = g.sha(item["external_id"].encode())[:10]
        version = g.sha((item["body"] + str(m.get("filename", ""))).encode())
        body = g.sha(item["body"].encode())
        if ledger.get(key, {}).get("version") == version:
            ledger[key]["body"] = body
            continue
        try:
            meta = media.fetch_waha_image(g.DB, cfg, m)
            ledger[key] = {"version": version, "meta": meta, "body": body}
            g.save(index, ledger)
        except Exception as exc:
            print("unavailable", type(exc).__name__)
    g.save(index, ledger)
    if len(rows) >= 300:
        (D / "full-preview.done").touch()
    print("verified posters", len(ledger))


if __name__ == "__main__":
    os.umask(0o077)
    with (D / "posters.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run()

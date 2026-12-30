"""Restore original transcriptions where the prior route was not image-capable.

Preserves the pre-change database in a separate SQLite backup; never modifies
original poster/PDF bytes. Idempotent. Run with the archive worker lock held.
"""
import argparse
import fcntl
import os
import sqlite3
import time
from pathlib import Path
from deploy.vision_archive import D, connect, sync_exports

def repair(db):
    rows=db.execute("""SELECT p.digest,p.n,r.original_md,r.original_model
       FROM pages p LEFT JOIN page_revisions r USING(digest,n)
       WHERE p.model='DeepSeek/RouterPlus-high-vision'""").fetchall()
    if any(md is None or model is None for _,_,md,model in rows):
        raise ValueError("original transcription missing; no repair applied")
    with db:
        for digest,n,md,model in rows:
            db.execute("UPDATE pages SET md=?,model=? WHERE digest=? AND n=?", (md,model,digest,n))
            db.execute("DELETE FROM lookup WHERE digest=? AND n=?", (digest,n))
            db.execute("INSERT INTO lookup VALUES(?,?,?)", (digest,n,md))
            db.execute("UPDATE documents SET updated=? WHERE digest=?", (int(time.time()),digest))
            db.execute("INSERT OR IGNORE INTO pending_export VALUES(?)", (digest,))
            db.execute("DELETE FROM vision_review_retry WHERE digest=? AND n=?", (digest,n))
    return len(rows)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--backup",type=Path,required=True)
    a=p.parse_args()
    os.umask(0o077)
    with (D/"worker.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with connect(D) as db:
            if a.backup.exists():raise FileExistsError(a.backup)
            a.backup.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            with sqlite3.connect(a.backup) as backup: db.backup(backup)
            print("restored:",repair(db))
            sync_exports(db,D)

if __name__=="__main__":main()

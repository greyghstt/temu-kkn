"""Publish one private, consistent SQLite input for the read-only semantic service."""
import argparse
import os
import sqlite3
import tempfile
import time
from pathlib import Path


def publish(source: Path, target: Path):
    source=source.resolve(strict=True)
    target=target.absolute()
    if target.is_symlink() or target.resolve()==source or target.parent.resolve()!=source.parent:
        raise ValueError("snapshot must be a distinct regular path next to Radar")
    fd,name=tempfile.mkstemp(prefix=".semantic-snapshot-",suffix=".sqlite",dir=target.parent)
    os.close(fd)
    tmp=Path(name)
    try:
        deadline=time.monotonic()+30
        def progress(status,remaining,total):
            if time.monotonic()>deadline:raise TimeoutError("snapshot source busy")
        src=sqlite3.connect(source.as_uri()+"?mode=ro",uri=True,timeout=5)
        dst=sqlite3.connect(tmp,timeout=5)
        try:
            src.backup(dst,pages=256,progress=progress,sleep=.05)
            # A standalone read-only consumer must never need WAL sidecars.
            if dst.execute("PRAGMA journal_mode=DELETE").fetchone()[0]!="delete":
                raise RuntimeError("snapshot is not standalone")
            if dst.execute("PRAGMA quick_check").fetchall()!=[("ok",)]:
                raise RuntimeError("snapshot integrity failed")
        finally:
            dst.close()
            src.close()
        with tmp.open("rb") as f:os.fsync(f.fileno())
        os.replace(tmp,target)
        fd=os.open(target.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",type=Path,default=Path("data/radar.sqlite"))
    args=parser.parse_args()
    os.umask(0o077)
    publish(args.db,args.db.parent/"radar-semantic.sqlite")
    print("semantic input snapshot ready")

if __name__=="__main__":main()

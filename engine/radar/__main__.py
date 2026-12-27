import argparse
import json
import os
import fcntl
from datetime import date
from pathlib import Path
from .collector import Waha,read_jsonl,normalize
from .store import connect,ingest
from . import operations as ops
from . import media

def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description="Grey KKN Radar ingestion (no scheduler)")
    p.add_argument("--config",default="config/local.json" if Path("config/local.json").exists() else "config/default.json")
    p.add_argument("--db",default="data/radar.sqlite")
    sub=p.add_subparsers(dest="command",required=True)
    imp=sub.add_parser("import")
    imp.add_argument("path")
    imp.add_argument("--fixture",action="store_true")
    sync=sub.add_parser("sync-waha")
    sync.add_argument("--limit",type=int,default=50)
    sync.add_argument("--pages",type=int,default=2)
    sub.add_parser("status")
    an=sub.add_parser("analyze");an.add_argument("--opencode","--hermes",dest="hermes",action="store_true");an.add_argument("--limit",type=int,default=30);an.add_argument("--notify",action="store_true")
    for name in ("digest","reminders"):
        s=sub.add_parser(name);s.add_argument("--queue",action="store_true");s.add_argument("--as-of",type=date.fromisoformat)
    mark=sub.add_parser("shortlist");mark.add_argument("external_id");mark.add_argument("state",choices=["interested","applied","skip"])
    sub.add_parser("health");sub.add_parser("deliver");sub.add_parser("cycle")
    bk=sub.add_parser("backup");bk.add_argument("path")
    attach=sub.add_parser("attach");attach.add_argument("external_id");attach.add_argument("path")
    a=p.parse_args()
    cfg=json.loads(Path(a.config).read_text())
    if cfg["channel_url"]!="https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D" or cfg["source_key"]!="biro-jodoh-kkn-ugm":
        p.error("Unexpected source configuration")
    db=Path(a.db)
    if a.command=="import" and a.fixture and db.name=="radar.sqlite":
        p.error("Fixture import requires separate test database")
    if a.command=="sync-waha":
        adapter=Waha(cfg,media_handler=lambda m:media.fetch_waha_image(db,cfg,m))
    if a.command=="cycle":
        adapter=Waha(cfg,media_handler=lambda m:media.fetch_waha_image(db,cfg,m));ops.destination(cfg)
    if a.command=="deliver":ops.destination(cfg)
    db.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    lock=open(str(db)+".lock","a")
    fcntl.flock(lock,fcntl.LOCK_EX)
    conn=connect(db,cfg)
    try:
        if a.command=="import":
            result=ingest(conn,cfg,read_jsonl(a.path,cfg,"fixture" if a.fixture else "manual"),
                          "fixture" if a.fixture else "manual_sample")
        elif a.command=="sync-waha":
            result=ingest(conn,cfg,adapter.history(a.limit,a.pages),"bounded_history_unverified")
        elif a.command=="analyze":result=ops.analyze(conn,cfg,a.limit,a.hermes,notify=a.notify,db_path=db)
        elif a.command=="attach":
            row=conn.execute("SELECT r.* FROM revisions r JOIN posts p ON p.source_key=r.source_key AND p.external_id=r.external_id AND p.current_hash=r.revision_hash WHERE r.source_key=? AND r.external_id=?",(cfg['source_key'],a.external_id)).fetchone()
            if not row:raise ValueError('Post not found')
            meta,info=media.attach(db,a.path);items=json.loads(row['media_json']);items=[m for m in items if m.get('sha256')!=meta['sha256'] and m.get('status')!='metadata_only'];items.append(meta)
            item=normalize(dict(source_key=cfg['source_key'],external_id=a.external_id,body=row['body'],published_at=row['published_at'],media=items,withdrawn=bool(row['withdrawn'])),cfg,row['provenance'])
            result=ingest(conn,cfg,[item],"manual_attachment");result['image']=info
        elif a.command=="digest":result=ops.digest(conn,cfg,a.as_of,a.queue)
        elif a.command=="reminders":result=ops.reminders(conn,a.as_of,a.queue)
        elif a.command=="shortlist":ops.mark(conn,cfg["source_key"],a.external_id,a.state);result={"state":a.state}
        elif a.command=="health":result=ops.health(conn,cfg)
        elif a.command=="deliver":result=ops.deliver(conn,cfg)
        elif a.command=="backup":ops.backup(conn,a.path);result={"backup":"ok"}
        elif a.command=="cycle":
            # Reconcile at configured cadence; no background scheduler until activation.
            initial=not conn.execute("SELECT last_success FROM sources WHERE source_key=?",(cfg['source_key'],)).fetchone()[0]
            try:result={"sync":ingest(conn,cfg,adapter.history(),"bounded_history_unverified")}
            except Exception as e:result={"sync_error":type(e).__name__}
            result['analysis']=ops.analyze(conn,cfg,limit=5,use_hermes=True,notify=not initial,db_path=db)
            from .intelligence import TZ
            from datetime import datetime
            if datetime.now(TZ).hour==20:ops.digest(conn,cfg,queue=True)
            ops.reminders(conn,queue=True);result["delivery"]=ops.deliver(conn,cfg)
        else:
            result={t:conn.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("posts","revisions","analysis_queue","runs")}
            result["sources"]=[dict(x) for x in conn.execute("SELECT * FROM sources")]
            result["latest_run"]=[dict(x) for x in conn.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 1")]
        print(json.dumps(result,ensure_ascii=False,indent=2))
    finally:
        conn.close()
        lock.close()

if __name__=="__main__":
    main()

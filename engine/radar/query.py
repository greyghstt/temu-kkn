"""Strictly read-only Hermes skill interface."""
import argparse,json,sqlite3
from pathlib import Path
from datetime import date
from .intelligence import today
def search(db,query="",limit=30,include_archive=False,*,registry=None,unit=None,post_id=None,as_of=None):
    if not 1<=limit<=100:raise ValueError("Invalid limit")
    c=sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro",uri=True)
    c.row_factory=sqlite3.Row
    try:
        rows=c.execute("""SELECT p.external_id,p.source_key,p.current_hash,r.body,r.source_url,r.provenance,a.result
        FROM posts p JOIN revisions r ON p.source_key=r.source_key AND p.external_id=r.external_id AND p.current_hash=r.revision_hash
        JOIN analysis_queue q ON q.source_key=p.source_key AND q.external_id=p.external_id AND q.revision_hash=p.current_hash
        JOIN analyses a ON a.queue_id=q.id ORDER BY p.last_seen DESC""")
        out=[]
        for r in rows:
            if r["provenance"]=="fixture":continue
            if post_id is not None and r["external_id"]!=post_id:continue
            a=json.loads(r["result"])
            if not include_archive and (a["tier"]=="archive" or (a["deadline"] and date.fromisoformat(a["deadline"])<(as_of or today()))):continue
            if query.casefold() not in (r["body"]+" "+json.dumps(a,ensure_ascii=False)).casefold():continue
            item={"id":r["external_id"],"source":r["source_url"],"analysis":a}
            if registry is not None:
                context=registry.match(a,r["external_id"],r["source_key"])
                if unit is not None and (not context or context["unit_id"]!=unit):continue
                shortlist=c.execute("SELECT state FROM shortlist WHERE source_key=? AND external_id=?",(r['source_key'],r['external_id'])).fetchone()
                item.update(source_key=r['source_key'],revision_hash=r['current_hash'],application=context,radar_shortlist=shortlist[0] if shortlist else None)
            out.append(item)
            if len(out)>=limit:break
        return out
    finally:c.close()
def main():
    p=argparse.ArgumentParser();p.add_argument("--db",default="data/radar.sqlite");p.add_argument("--text",default="");p.add_argument("--limit",type=int,default=30);p.add_argument("--include-archive",action="store_true");a=p.parse_args()
    print(json.dumps(search(a.db,a.text,a.limit,a.include_archive),ensure_ascii=False,indent=2))
if __name__=="__main__":main()

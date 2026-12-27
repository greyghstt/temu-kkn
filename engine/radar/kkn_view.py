"""Combined read-only view. Academic status and Radar opportunity remain distinct."""
import argparse,json,sqlite3
from pathlib import Path
from .kkn_context import ROOT,load
from .query import search

RADAR=Path(__file__).resolve().parents[1]

def source_state(db):
    c=sqlite3.connect(Path(db).resolve().as_uri()+"?mode=ro",uri=True)
    c.row_factory=sqlite3.Row
    try:
        source=c.execute("SELECT source_key,coverage,last_success FROM sources WHERE source_key=?",("biro-jodoh-kkn-ugm",)).fetchone()
        return {"source":dict(source) if source else None,"stored_nonfixture_posts":c.execute("""SELECT count(*) FROM posts p JOIN revisions r ON p.source_key=r.source_key AND p.external_id=r.external_id AND p.current_hash=r.revision_hash WHERE r.provenance<>'fixture'""").fetchone()[0]}
    finally:c.close()

def view(db,root=ROOT,text="",unit=None,post=None,include_archive=False,limit=30,as_of=None):
    registry=load(root)
    if unit and unit not in registry.units:raise ValueError("Unknown canonical unit")
    results=search(db,text,limit,include_archive or post is not None,registry=registry,unit=unit,post_id=post,as_of=as_of)
    return {"canonical_workspace":str(registry.root),"status_source":"00_admin/STATUS.md",
            "units":[u for k,u in registry.units.items() if not unit or k==unit],
            "priority_program_interests":registry.interests,
            "interest_source":"03_programs/IDE_PROKER.md",
            "radar":source_state(db),"opportunities":results,
            "notice":"Status seleksi berasal dari workspace KKN, bukan kesimpulan AI. Hasil Radar adalah postingan teranalisis; kosong bukan berarti tidak ada oprec. Tidak ada pengiriman atau perubahan data."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",default=str(RADAR/"data/radar.sqlite"))
    p.add_argument("--text",default="")
    p.add_argument("--unit",help="Canonical unit slug")
    p.add_argument("--post",help="Exact Radar post ID; includes archived results")
    p.add_argument("--include-archive",action="store_true")
    p.add_argument("--limit",type=int,default=30)
    a=p.parse_args()
    print(json.dumps(view(a.db,text=a.text,unit=a.unit,post=a.post,include_archive=a.include_archive,limit=a.limit),ensure_ascii=False,indent=2))
if __name__=="__main__":main()

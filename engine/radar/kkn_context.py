"""Read-only bridge to the canonical KKN workspace; no private documents or services."""
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

ROOT=Path.home()/".local/share/temu-kkn/context"
SOURCE="biro-jodoh-kkn-ugm"
YEAR=2027
PERIOD=2
STATUS="00_admin/STATUS.md"
HEADER=["Unit","Pilihan divisi","Status terakhir yang didukung bukti","Langkah berikutnya"]
LINK=re.compile(r"^\[([^\]]+)\]\(\.\./02_applications/([a-z0-9]+(?:-[a-z0-9]+)*)/README\.md\)(?:,\s*(.*))?$")
POST=re.compile(r"^- Radar post ID: `([^`\r\n]{1,512})`\s*$",re.M)

def safe_path(root,rel):
    root=Path(root)
    p=root/rel
    if root.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
        raise ValueError("Unsafe canonical path")
    for part in [p,*p.parents]:
        if part==root:break
        if part.is_symlink():raise ValueError("Symlink in canonical path")
    return p

def read(root,rel):
    p=safe_path(root,rel)
    if not p.is_file() or p.stat().st_size>256_000:raise ValueError("Missing or oversized canonical document")
    return p.read_text(encoding="utf-8")

def normalize(value):
    if not isinstance(value,str):return ""
    return " ".join(re.findall(r"[\w]+",unicodedata.normalize("NFKC",value).casefold()))

def names(value):
    n=normalize(value)
    # Year suffix is cosmetic only after explicit period/year validation.
    n=re.sub(r"\s+2027$","",n)
    return {n} if n else set()

@dataclass(frozen=True)
class Registry:
    root: Path
    units: dict
    interests: list
    bindings: dict

    def match(self,analysis,post_id,source_key=SOURCE):
        if source_key!=SOURCE:return None
        period,year=analysis.get("period"),analysis.get("year")
        if (period is not None and period!=PERIOD) or (year is not None and year!=YEAR):return None
        slug=self.bindings.get(post_id)
        method="manual_post_id"
        if slug is None:
            if period!=PERIOD or year!=YEAR:return None
            candidates=[s for s,u in self.units.items() if names(analysis.get("team")) & names(u["name"])]
            if len(candidates)!=1:return None
            slug=candidates[0];method="exact_name_period"
        return {"matched_by":method,**self.units[slug]}

def load(root=ROOT):
    root=Path(root)
    rows=read(root,STATUS).splitlines()
    units={};bindings={};table=False
    for line in rows:
        if not line.startswith("|"):
            if table and units:break
            continue
        cells=[x.strip() for x in line.strip().strip("|").split("|")]
        if cells==HEADER:table=True;continue
        if not table:continue
        if len(cells)==4 and all(re.fullmatch(r":?-+:?",x) for x in cells):continue
        if len(cells)!=4:raise ValueError("Invalid canonical status table row")
        match=LINK.fullmatch(cells[0])
        if not match:raise ValueError("Unit row must link to its canonical README")
        name,slug,location=match.groups()
        if slug in units:raise ValueError("Duplicate unit slug")
        rel=f"02_applications/{slug}/README.md"
        profile=read(root,rel)
        for eid in POST.findall(profile):
            if eid in bindings and bindings[eid]!=slug:raise ValueError("Radar ID bound to multiple units")
            bindings[eid]=slug
        sources=safe_path(root,f"02_applications/{slug}/sources")
        guidebooks=[]
        if sources.is_dir():
            for p in sorted(sources.glob("guidebook*.pdf")):
                if safe_path(root,p.relative_to(root)).is_file():guidebooks.append(str(p.relative_to(root)))
        units[slug]={"unit_id":slug,"name":name,"location_label":location,"division_choice":cells[1],
                     "application_status":cells[2],"next_action":cells[3],"profile":rel,
                     "guidebooks":guidebooks,"status_source":STATUS}
    if not table:raise ValueError("Canonical status table missing")
    interests=[]
    for line in read(root,"03_programs/IDE_PROKER.md").splitlines():
        m=re.match(r"^\|\s*★\s*(.*?)\s*\|",line)
        if m:interests.append(m[1])
    return Registry(root,units,interests,bindings)

def optional():
    try:return load()
    except (OSError,ValueError):return None

def report_context(registry,analysis,row):
    if registry is None or row["provenance"]=="fixture":return []
    unit=registry.match(analysis,row["external_id"],row["source_key"])
    if not unit:return []
    return [
        "Workspace KKN (status tercatat saat laporan dibuat): "+unit["application_status"],
        "Tindak lanjut tercatat: "+unit["next_action"],
        "Profil unit: "+unit["unit_id"]+" | Guidebook lokal: "+("tersedia" if unit["guidebooks"] else "belum tersedia"),
    ]

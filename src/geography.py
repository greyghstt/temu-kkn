"""Conservative location normalization, with scoped Indonesian place aliases.

Only apply to a location value or a phrase identifying the destination. A team
name, a student's origin or a contact address is not location evidence.
"""
import re

# Administrative geography: BPS/local government references in docs.
ALIASES = (
    (r"daerah bangka|pulau bangka|bangka", "Bangka", "Kepulauan Bangka Belitung"),
    (r"sumba barat daya|sumba timur|sumba tengah|sumba barat|pulau sumba|sumba", "Sumba", "Nusa Tenggara Timur"),
    (r"kepulauan selayar|selayar", "Kepulauan Selayar", "Sulawesi Selatan"),
    (r"tana lia", "Tana Lia", "Kalimantan Utara"),
    (r"maratua", "Maratua", "Kalimantan Timur"),
    (r"mandeh", "Mandeh", "Sumatera Barat"),
    (r"gunungwungkal", "Gunungwungkal", "Jawa Tengah"),
    (r"tojo una[- ]una|kepulauan tog[ei]an|tog[ei]an", "Togean", "Sulawesi Tengah"),
)
PATTERNS = [(re.compile(r"(?<!\w)(?:"+p+r")(?!\w)", re.I), label, province) for p,label,province in ALIASES]

def location_province(value):
    from export_data import geo, PROV_RE, PROVINCES
    value=str(value or "")
    explicit={v for m in PROV_RE.finditer(value) for k,v in PROVINCES.items() if k.casefold()==m[0].casefold()}
    aliases={prov for pattern,_,prov in PATTERNS if pattern.search(value)}
    # A substring of an explicit province is not an independent location.
    if explicit:
        return next(iter(explicit)) if len(explicit)==1 else None
    if len(aliases)>1:return None
    return next(iter(aliases)) if aliases else geo(value)

def destination_hint(texts):
    found={}
    for body in texts:
        body=re.sub(r"https?://\S+","",body)
        for pattern,label,province in PATTERNS:
            for m in pattern.finditer(body):
                prefix=body[max(0,m.start()-85):m.start()]
                if re.search(r"(?i)\b(?:berlokasi|lokasi(?: penerjunan)?|kkn|pengabdian|cerita|masyarakat|berkontribusi|berkegiatan)\b[^.!?\n]{0,65}\bdi\s+(?:daerah\s+|pulau\s+)?$",prefix) or re.search(r"(?i)\bbersama masyarakat\s+$",prefix):
                    found.setdefault(province,set()).add(m[0].title())
    if len(found)!=1:return None
    return max(next(iter(found.values())),key=lambda s:(len(s),s))

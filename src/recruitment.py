"""Source-bound recruitment intent, separate from the temporal status."""
import hashlib
import re
from difflib import SequenceMatcher

TEASER = re.compile(r"\b(?:coming\s+soon|segera\s+hadir)\b", re.I)
OPENING = re.compile(r"\b(?:coming\s+soon|segera\s+hadir)\s*[:!–—-]?\s*(?:open\s+recruitmen\w*|rekrutmen|oprec|pendaftaran)\b|\b(?:pendaftaran|rekrutmen|oprec|kesempatan.{0,65}bergabung|kesempatan.{0,65}(?:menjadi bagian|turut))\b.{0,55}\b(?:akan|sebentar lagi)\s+(?:segera\s+)?dibuka\b", re.I)
CP = re.compile(r"\b(?:contact\s+person|narahubung|hubungi|langsung\s+(?:pc|chat)|personal\s+chat|\bcp\s*[:(])\b|\b(?:cp|narahubung)\s*[:(]", re.I)
INVITE = re.compile(r"\b(?:sedang\s+mencari|mencari\s+(?:teman|mahasiswa|anggota|rekan|beberapa|orang)|dicari|calling\s+out|looking\s+for|buka\s+(?:kesempatan|rekrutmen)|membuka\s+(?:kesempatan|rekrutmen)|open\s+recruitmen\w*|open\s+pengusung|(?:rekrutmen|recruitment|oprec)\s+(?:calon\s+)?(?:anggota\s+)?tim\s+(?:inti\s+)?pengusung|daftarkan\s+diri(?:mu)?|building\s+the\s+team|lagi\s+cari|bergabung)\b",re.I)
LIMITED = re.compile(r"\b(?:close[ds]?\s+recruitmen\w*|rekrutmen\s+tertutup|melengkapi\s+(?:kekuatan\s+)?tim|anggota\s+tambahan|tim\s+(?:inti\s+)?pengusung|tim\s+bidding)\b",re.I)

def mode(text, has_form=False, kind="unknown"):
    plain = re.sub(r"[*_~]", "", text or "")
    head = " ".join(plain.splitlines()[:5])[:420]
    if TEASER.search(head):
        return "upcoming" if OPENING.search(plain) else "info"
    if LIMITED.search(plain) and INVITE.search(plain) and (CP.search(plain) or has_form):
        return "direct"
    if not has_form and CP.search(plain) and INVITE.search(plain):
        return "direct"
    return "scheduled" if kind in ("recruitment","extension","closing","initiator") else "unspecified"

def confirmed_completion(text):
    plain=re.sub(r"[*_~]", "", text or "")
    return bool(re.search(r"\bterima kasih (?:telah|sudah) (?:mendaftarkan diri|mendaftar)\b", plain,re.I)
        and re.search(r"\b(?:kelolosan|hasil seleksi|tahapan berikutnya|tahap selanjutnya)\b",plain,re.I))

def last_day(text):
    head=" ".join(re.sub(r"[*_~]","",text or "").splitlines()[:5])[:350]
    return bool(re.search(r"\b(?:hari terakhir|last day|pendaftaran terakhir)\b",head,re.I)
        and re.search(r"\b(?:open\s+recruitmen\w*|rekrutmen|oprec|pendaftaran|tim\s+pengusung)\b",head,re.I)
        and not re.search(r"\b(?:besok|h-1|tomorrow)\b",head,re.I))

def private_keys(body):
    """Compare declared social identities / contacts without exposing them."""
    social=set()
    for line in (body or "").splitlines():
        m=re.search(r"(?:instagram|tiktok|ig)(?:\s*[/&]\s*(?:instagram|tiktok|youtube|ig))*\s*[:➢→]\s*@?([a-zA-Z0-9_.]{4,40})\b",line,re.I)
        if m:
            handle=m[1].casefold().strip("._")
            if handle and handle not in {"instagram","tiktok","birojodohkkn","birojodohkknugm"}:
                social.add(hashlib.sha256(handle.encode()).hexdigest())
    phone=set()
    for m in re.finditer(r"(?<!\d)(?:\+?62|0)8(?:[ .()–-]*\d){8,12}(?!\d)",body or ""):
        n=re.sub(r"\D","",m[0])
        if n.startswith("62"):n="0"+n[2:]
        if 10<=len(n)<=14:phone.add(hashlib.sha256(n.encode()).hexdigest())
    return sorted(social),sorted(phone)

def direct_repost(a,b):
    if a.get("recruitmentMode")!="direct" or b.get("recruitmentMode")!="direct":return False
    if not set(a.get("_contacts",[]))&set(b.get("_contacts",[])):return False
    if not a.get("location") or not b.get("location"):return False
    clean=lambda t:re.sub(r"[^a-z0-9]+"," ",str(t or "").casefold()).strip()
    if clean(a["location"])!=clean(b["location"]):return False
    x,y=clean(a.get("body")),clean(b.get("body"))
    return bool(len(x)>150 and len(y)>150 and SequenceMatcher(None,x,y,autojunk=False).ratio()>=.92)

#!/usr/bin/python3
"""Private, incremental guidebook fetch. No Radar writes, no session, no callbacks."""
import argparse
import collections
import datetime as dt
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import tempfile
import time
import unicodedata
from urllib.parse import urlsplit, urljoin, parse_qs

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / 'data/guidebooks'
DB = ROOT / 'data/radar.sqlite'
MAX_BYTES = 150*1024**2
MAX_CACHE = 8*1024**3
DAY = 86400
SOURCE = 'biro-jodoh-kkn-ugm'
SHORT = {'bit.ly','s.id','tinyurl.com','bitly.com'}
DRIVE = {'drive.google.com','drive.usercontent.google.com','docs.google.com'}
HOSTS = SHORT | DRIVE | {'canva.link','www.canva.com','online.fliphtml5.com','alorcarita.app','linktr.ee'}
LABEL = re.compile(r'guide\s*book|guide|gbook|panduan|boo[kc]let|buklet|\bgb\b',re.I)
BARE = '|'.join(re.escape(h) for h in sorted(HOSTS))
LINK = re.compile(r'(?:https?://|(?<![\w./@-])(?=(?:'+BARE+r')/))[^\s<>"\x00-\x20\]\)\}]+',re.I)

class Reject(ValueError):
    pass

def sha(b):
    return hashlib.sha256(b).hexdigest()

def save(path,obj):
    tmp = path.with_suffix(f'.{os.getpid()}.part')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=1)+'\n')
    tmp.replace(path)

def read(path):
    return json.loads(path.read_text()) if path.exists() else {}

def checked(url):
    if len(url)>1024: raise Reject('invalid-url')
    if re.match(r'^https?://accounts\.google\.com(?:/|$)',url,re.I): raise Reject('access-required')
    if re.search(r'[^\x21-\x7e]|[\\@#]',url):
        raise Reject('invalid-url')
    p=urlsplit(url)
    if p.scheme!='https' or p.netloc not in HOSTS or not p.path.startswith('/'):
        raise Reject('unsupported-host')
    if p.netloc in SHORT and not re.fullmatch('/[a-zA-Z0-9_.-]+/?',p.path):
        raise Reject('unsupported-path')
    return p

def candidates(body):
    txt=unicodedata.normalize('NFKC',body).replace('\u200b','')
    seen=set()
    last=0
    for m in LINK.finditer(txt):
        before=txt[max(last,m.start()-80):m.start()]
        last=m.end()
        u=m[0].rstrip('.,;:*~_\x60!\'\u2019\u201d\u2026').replace('http://','https://',1)
        if not u.startswith('https://'):
            u='https://'+u
        u=u.partition('#')[0]
        try:
            p=checked(u)
        except ValueError:
            continue
        if u in seen or re.search(r'(?:token|password|auth|session|signature|api_key|secret)=',p.query,re.I):
            continue
        if not (LABEL.search(p.path) or p.path.lower().endswith('.pdf')):
            labels=list(LABEL.finditer(before))
            if not labels or re.search(r'^/(?:form|daftar|pendaftaran|registration)',p.path,re.I):
                continue
            tail=re.sub(r'^\s*pendaftaran(?=\s|[*:]|$)','',before[labels[-1].end():],flags=re.I)
            if re.search('daftar|form|registration|kontak|narahubung|instagram|\\bcp\\b|contact',tail,re.I):
                continue
        seen.add(u)
        yield u

def current_rows():
    """Read only. A systemd sandbox cannot create SQLite WAL sidecars."""
    from contextlib import closing
    sql="""SELECT p.external_id,r.body FROM posts p JOIN revisions r USING(source_key,external_id)
           WHERE p.source_key=? AND r.revision_hash=p.current_hash AND r.withdrawn=0
           ORDER BY r.published_at DESC"""
    try:
        with closing(sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True)) as db:
            return db.execute(sql,(SOURCE,)).fetchall()
    except sqlite3.OperationalError as exc:
        if 'unable to open database file' not in str(exc):raise
    # The CLI holds this exclusive lock until its write connection closes.
    # Only read a private, checkpointed copy. Never ignore a nonempty WAL.
    with Path(str(DB)+'.lock').open('rb') as lock, tempfile.TemporaryDirectory() as temp:
        fcntl.flock(lock,fcntl.LOCK_SH)
        wal=Path(str(DB)+'-wal')
        if wal.exists() and wal.stat().st_size:
            raise sqlite3.OperationalError('WAL needs live read')
        copy=Path(temp)/'snapshot.db'
        shutil.copyfile(DB,copy)
        with closing(sqlite3.connect(copy.as_uri()+'?immutable=1',uri=True)) as db:
            if db.execute('PRAGMA quick_check').fetchone()!=('ok',):raise ValueError('bad snapshot')
            return db.execute(sql,(SOURCE,)).fetchall()

def postings(rows=None):
    return {sha(i.encode())[:10]:urls for i,b in (current_rows() if rows is None else rows)
            if (urls:=list(candidates(b)))}

def pinned(host):
    ips={x[4][0] for x in socket.getaddrinfo(host,443,socket.AF_INET,socket.SOCK_STREAM)}
    if not ips or not all(ipaddress.ip_address(ip).is_global and not ipaddress.ip_address(ip).is_multicast for ip in ips):
        raise Reject('dns-denied')
    return host+':443:'+sorted(ips)[0]

def request(url,file=None):
    p=checked(url)
    args=['/usr/bin/prlimit','--fsize='+str(MAX_BYTES),'--','/usr/bin/curl','-q','--globoff','-sS','--proto','=https','--noproxy','*','--resolve',pinned(p.hostname),
          '--connect-timeout','6','--max-time','38','--max-filesize',str(MAX_BYTES),
          '-w','%{http_code}\n%{redirect_url}','-o',str(file or '/dev/null')]
    if file is None:
        args+=['-I']
    proc=subprocess.run(args+['--',url],capture_output=True,env={'PATH':'/usr/bin'},timeout=45)
    if proc.returncode:
        raise Reject('oversize' if proc.returncode==63 else f'curl-{proc.returncode}')
    code,_,redirect=proc.stdout.decode('ascii','replace').partition('\n')
    if code in ('301','302','303','307','308') and redirect:
        return urljoin(url,redirect)
    if code!='200':
        raise Reject('http-'+code)
    return None

def direct(p):
    if p.hostname not in DRIVE:
        return None
    if p.hostname=='docs.google.com':
        if re.match(r'^/forms?(?:/|$)',p.path):
            raise Reject('unsupported-docs-form')
        m=re.match(r'^/document/(?:u/\d+/)?d/([\w-]+)(?:/|$)',p.path)
        if not m or not re.fullmatch(r'[a-zA-Z0-9_-]{15,100}',m[1]):
            raise Reject('unsupported-docs-link')
        return 'https://docs.google.com/document/d/'+m[1]+'/export?format=pdf'
    m=re.match(r'^/(?:drive/(?:u/\d+/)?)?file/d/([\w-]+)(?:/|$)',p.path)
    q=parse_qs(p.query)
    fid=m[1] if m else q.get('id',[''])[0] if re.fullmatch(r'/(?:drive/(?:u/\d+/)?)?(?:open|uc|download)/?',p.path) else ''
    if not re.fullmatch(r'[a-zA-Z0-9_-]{15,100}',fid):
        raise Reject('unsupported-drive-link')
    key=q.get('resourcekey',[''])[0]
    return ('https://drive.usercontent.google.com/download?id='+fid+'&export=download'
            + ('&resourcekey='+key if re.fullmatch('[a-zA-Z0-9_-]{1,128}',key) else ''))


class MultipleGuides(Reject):
    def __init__(self,ids):
        super().__init__("multiple-guides")
        self.urls=["https://drive.google.com/file/d/"+i+"/view" for i in sorted(ids)]


def files_for(record):
    return [record["file"]] if record.get("file") else record.get("variants",[])


def folder_target(raw):
    ids=set()
    folders=set()
    for tag in re.finditer(r'<tr\b[^>]*data-id="([A-Za-z0-9_-]{15,100})"[^>]*>(.*?)</tr>',raw,re.S):
        folders_here=re.findall(r'aria-label="([^"]{1,240} Shared folder)"',tag[2])
        if any(LABEL.search(n) and not re.search(r'cv|komitmen|surat|berkas|portofolio|pendaftar|template|formulir',n,re.I) for n in folders_here):
            folders.add(tag[1])
        names=re.findall(r'(?:aria-label|data-tooltip)="([^"]{1,240} PDF(?: Shared)?)"',tag[2])
        if any(LABEL.search(name) and not re.search(r'\bcv\b|surat|komitmen|ketua|pernyataan|tugas|template|proposal|portofolio',name,re.I) for name in names):
            ids.add(tag[1])
    if not ids and len(folders)==1:
        return "https://drive.google.com/drive/folders/"+folders.pop()
    if 2<=len(ids)<=3:
        raise MultipleGuides(ids)
    if len(ids)!=1:
        raise Reject('folder-manual')
    return 'https://drive.google.com/file/d/'+ids.pop()+'/view'

def fetch(url,known,trail):
    with tempfile.TemporaryDirectory(dir=CACHE) as d:
        f=Path(d)/'new.pdf'
        for _ in range(5):
            if url in trail:
                raise Reject('redirect-loop')
            p=checked(url)
            trail.append(url)
            if p.hostname=='drive.google.com' and re.fullmatch(r'/drive/(?:u/\d+/)?folders/[\w-]+/?',p.path):
                nxt=request(url,f)
                if nxt:
                    dest=checked(nxt)
                    if dest.hostname!='drive.google.com' or not re.fullmatch(r'/drive/(?:u/\d+/)?folders/[\w-]+/?',dest.path):
                        raise Reject('folder-redirect')
                    url=nxt
                    continue
                if f.stat().st_size>3000000:
                    raise Reject('large-folder')
                url=folder_target(f.read_text(errors='replace'))
                continue
            target=direct(p)
            if target:
                if url!=target:
                    trail.append(target)
            if p.hostname in SHORT:
                url=request(url)
                if url:
                    continue
                raise Reject('shortlink-page')
            if not target:
                raise Reject('web-only')
            if target in known and (CACHE/known[target]).exists():
                return known[target]
            nxt=request(target,f)
            if nxt:
                url=nxt
                continue
            if not (64<f.stat().st_size<=MAX_BYTES):
                raise Reject('size')
            with f.open('rb') as src:
                if not src.read(8).startswith(b'%PDF-'):
                    raise Reject('not-public-pdf')
                src.seek(-min(f.stat().st_size,8192),2)
                if b'%%EOF' not in src.read():
                    raise Reject('incomplete')
                src.seek(0)
                filename=hashlib.file_digest(src,'sha256').hexdigest()+'.pdf'
            if not (CACHE/filename).exists():
                f.replace(CACHE/filename)
            known[target]=filename
            return filename
        raise Reject('redirect-limit')

def backfill(urls,ledger,count,until):
    used=sum(f.stat().st_size for f in CACHE.glob('*.pdf'))
    now=time.time()
    known={t:r['file'] for r in ledger.values() if r.get('file') and r.get('next',0)>now
           for t in r.get('trail',[]) if t.startswith('https://drive.usercontent.google.com/download?')}
    todo=sorted(urls,key=lambda u:ledger.get(u,{}).get('next',0))
    done=0
    for u in todo:
        if done>=count or time.monotonic()>until:
            break
        old=ledger.get(u,{})
        if old.get('next',0)>now:
            continue
        if used+MAX_BYTES>MAX_CACHE or shutil.disk_usage(CACHE).free<5*1024**3:
            print('Storage quota reached')
            break
        trail=[]
        rec={'time':int(time.time()),'trail':trail}
        try:
            try:
                filename=fetch(u,known,trail)
                rec.update(file=filename,next=now+14*DAY)
            except MultipleGuides as group:
                if used+MAX_BYTES*len(group.urls)>MAX_CACHE:
                    raise Reject("storage")
                variants=[]
                for candidate in group.urls:
                    # A second folder is never a PDF candidate.
                    variants.append(fetch(candidate,known,[]))
                unique=sorted(set(variants))
                if len(unique)==1:
                    rec.update(file=unique[0],next=now+14*DAY)
                else:
                    rec.update(variants=unique,reason="version-review",next=now+14*DAY)
            used=sum(f.stat().st_size for f in CACHE.glob('*.pdf'))
        except (ValueError,OSError,subprocess.SubprocessError) as exc:
            reason=str(exc) if isinstance(exc,Reject) else type(exc).__name__
            attempts=old.get('errors',0)+1
            rec.update(reason=reason,errors=attempts,next=now+min(7*DAY,3600*(2**min(attempts,8))))
            if prior:=old.get('file') or old.get('previous'):
                rec['previous']=prior
        ledger[u]=rec
        done+=1
        save(CACHE/'sources.json',ledger)
        print(done,rec.get('reason','downloaded'),flush=True)
        if rec.get('reason')=='http-429':
            break
        time.sleep(0.35)

TOPICS={
 'Prodi':r'\b(prodi|program studi|jurusan|ELINS|elektronika|saintek|agro|soshum|medika|FMIPA)\b',
 'Divisi':r'\b(divisi|sekben|humas|perkap|logistik|sponsorship|humpub|pubdok|kormanit|koordinator|perlengkapan)\b',
 'Syarat':r'\b(bersedia|berkomitmen|diutamakan|mahasiswa aktif|menguasai|wajib mengikuti|wajib melampirkan|memiliki kemampuan|memiliki komitmen)\b',
 'Jadwal':r'\b(november|desember|januari|februari|maret|april|mei|juni|juli|agustus|september|oktober)\b',
 'Biaya':r'\b(?:rp\.?\s*[0-9]|iuran anggota|biaya transportasi|biaya hidup|dana pribadi)',
}
def extract(raw):
    found={}
    for page,part in enumerate(raw.split('\f'),1):
        for line in part.splitlines():
            t=' '.join(unicodedata.normalize('NFKC',line).replace('\u200b','').split()).strip(' -•.')
            t=re.sub(r'\s*[·.]{4,}\s*\d*$', '',t).strip()
            if len(t)<15 or re.search(r'@|https?|\.(?:com|id|ly|ee|org)|[<>]|(?:\d[\s().\-]*){6,}|\.{3}|contact|narahubung|hubungi|\b(cp|wa|line|ig|NIM|NIK|rekening|telp|surel|telpon|phone|nomor)\b',t,re.I):
                continue
            if len(t)>144:
                head=t[:144]
                if t[144]!=' ' and ' ' in head:
                    head=head.rsplit(' ',1)[0]
                t=head
            t=t.rstrip(' ,;:-–—/&(')
            if not 15<=len(t)<=144:
                continue
            for topic,pattern in TOPICS.items():
                if not re.search(pattern,t,re.I):
                    continue
                if topic=='Jadwal' and (not re.search(r'\d',t) or re.search(r'\b(?:19\d\d|20[012]\d)\b',t) and not re.search(r'\b202[67]\b',t)):
                    continue
                if topic=='Divisi' and not re.search(r'\b(humas|perlengkapan|perkap|media|sekben|transportasi|logistik|dokumentasi|sponsorship|dana|publikasi|acara|desain|kormanit|sekretaris|bendahara|humpub|lokotrans|ddd\w?|dde|kesehatan|konsumsi)\b',t,re.I):
                    continue
                if topic=='Prodi' and re.search('komposisi|kolaborasi|terdiri dari|hadir|lengkap|lintas|melengkapi',t,re.I):
                    continue
                if topic=='Syarat' and not re.search(r'bersedia (meng|men|ber|ter|hadir|mel|tinggal|untuk)|mahasiswa aktif|menguasai|wajib|diutamakan|berkomitmen|memiliki kemampuan',t,re.I):
                    continue
                score=3*bool(re.search(r'ELINS|elektronika|jurusan|prodi|divisi|bersedia|pendaftaran|wawancara|iuran',t,re.I))+int(len(t)>38)
                if topic not in found or found[topic][0]<score:
                    found[topic]=score,dict(topic=topic,page=page,text=t)
                break
    return [found[k][1] for k in TOPICS if k in found]

def sandbox(src,*argv):
    guard=ROOT/'deploy/guidebook_guard.py'
    with tempfile.TemporaryFile(dir=CACHE) as out:
        cmd=['/usr/bin/python3','-IS',str(guard),*argv]
        subprocess.run(cmd,env={'PATH':'/usr/bin','OMP_THREAD_LIMIT':'1','LANG':'C.UTF-8'},
                       stdin=src,stdout=out,stderr=subprocess.DEVNULL,check=True,timeout=45 if argv[0]=='pdftocairo' else 18,cwd='/')
        out.seek(0)
        result=out.read()
        if len(result)>=9*1024**2:
            raise Reject('parser-size')
        return result

def analyze(filename):
    with (CACHE/filename).open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()+'.pdf'!=filename:
            raise Reject('hash')
        f.seek(0)
        info=sandbox(f,'pdfinfo','-').decode(errors='replace')
        m=re.search(r'^Pages:\s+(\d+)',info,re.M)
        if not m or not 1<=int(m[1])<=80:
            raise Reject('page-limit')
        pages=int(m[1])
        f.seek(0)
        txt=sandbox(f,'pdftotext','-layout','-','-').decode(errors='replace')
    return dict(pages=pages,evidence=extract(txt),method='text')

def ocr(filename,res,until):
    pages=res['pages']
    chunks=['']*pages
    for page in range(1,min(18,pages)+1):
        if time.monotonic()>until:
            return res
        with (CACHE/filename).open('rb') as f, tempfile.TemporaryFile(dir=CACHE) as jpg:
            jpg.write(sandbox(f,'pdftoppm','-f',str(page),'-l',str(page),'-scale-to','1450','-singlefile','-jpeg','-'))
            jpg.seek(0)
            chunks[page-1]=sandbox(jpg,'tesseract','stdin','stdout','-l','ind').decode(errors='replace')
    return dict(pages=pages,evidence=extract('\f'.join(chunks)),method='ocr')

def publish(posts,ledger,results):
    index={}
    for post,urls in posts.items():
        rows=[]
        for u in urls:
            rec=ledger.get(u,{})
            file=rec.get('file')
            res=results.get(file,{})
            stamp=dt.datetime.fromtimestamp(rec['time'],dt.timezone.utc).isoformat() if rec else None
            evidence=res.get('evidence',[])
            status='analyzed' if evidence else ('downloaded' if file else ('link' if rec else 'pending'))
            rows.append(dict(status=status,url=u,pages=res.get('pages',0),evidence=evidence,updated=stamp,method=res.get('method')))
        index[post]=max(rows,key=lambda g:('link','pending','downloaded','analyzed').index(g['status']))
        if len(rows)>1: index[post]['sources']=[r['url'] for r in rows]
    save(CACHE/'index.json',index)
    print(dict(collections.Counter(g['status'] for g in index.values())),flush=True)

def process(posts,ledger,until,nocr=2):
    out=CACHE/'analysis.json'
    results=read(out)
    files=list(dict.fromkeys(f for urls in posts.values() for u in urls for f in files_for(ledger.get(u,{}))))
    files=[f for f in files if re.fullmatch(r'[0-9a-f]{64}\.pdf',f) and (CACHE/f).is_file()]
    for f in files:
        if (f in results and results[f].get('rules')==2) or time.monotonic()>until:
            continue
        try:
            if results.get(f,{}).get('method')!='ocr':
                results[f]=analyze(f)
            results[f]['rules']=2
        except (ValueError,subprocess.SubprocessError,OSError) as exc:
            results[f]={'error':type(exc).__name__,'rules':2}
        save(out,results)
    publish(posts,ledger,results)
    for f in files:
        if nocr<=0 or time.monotonic()>until:
            break
        res=results.get(f,{})
        if res.get('method')!='text' or res['evidence'] or (CACHE/f).stat().st_size>MAX_BYTES:
            continue
        nocr-=1
        try:
            results[f]=ocr(f,res,until)
            results[f]['rules']=2
        except (ValueError,subprocess.SubprocessError,OSError) as exc:
            res.update(method='ocr-error',error=type(exc).__name__)
        save(out,results)
        publish(posts,ledger,results)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--limit',type=int,default=12)
    ap.add_argument('--seconds',type=int,default=315)
    ap.add_argument('--ocr',type=int,default=2)
    args=ap.parse_args()
    os.umask(0o077)
    CACHE.mkdir(mode=0o700,exist_ok=True)
    with (CACHE/'lock').open('a') as lock:
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            return
        posts=postings()
        urls=list(dict.fromkeys(u for items in posts.values() for u in items))
        ledger=read(CACHE/'sources.json')
        until=time.monotonic()+min(720,max(20,args.seconds))
        backfill(urls,ledger,min(120,args.limit),until-70)
        process(posts,ledger,until,args.ocr)
if __name__=='__main__':
    main()


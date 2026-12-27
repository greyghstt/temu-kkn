"""Bounded local media intake. No remote fetch or account access."""
import hashlib,json,os,re,subprocess,tempfile,urllib.parse,urllib.request
from pathlib import Path

MAX_BYTES=8*1024*1024
ROOT=Path(__file__).resolve().parents[1]
def media_dir(db):
    return Path(db).parent/"media"
def inspect(path):
    py=ROOT/".venv/bin/python"
    if not py.exists():raise RuntimeError("Media environment unavailable")
    script=ROOT/"radar/media_worker.py"
    p=subprocess.run([str(py),"-I",str(script),str(path)],capture_output=True,text=True,timeout=20)
    if p.returncode:raise ValueError("Image validation failed")
    return json.loads(p.stdout)
def attach(db,path):
    path=Path(path)
    if not path.is_file() or path.is_symlink() or path.stat().st_size>MAX_BYTES:raise ValueError("Invalid image input")
    data=path.read_bytes()
    if len(data)>MAX_BYTES:raise ValueError("Image too large")
    h=hashlib.sha256(data).hexdigest()
    folder=media_dir(db);folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    if data.startswith(b"\x89PNG\r\n\x1a\n"):ext="png";mime="image/png"
    elif data.startswith(b"\xff\xd8\xff"):ext="jpg";mime="image/jpeg"
    else:raise ValueError("Only PNG/JPEG accepted")
    dest=folder/(h+"."+ext)
    if not dest.exists():
        fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,"wb") as f:f.write(data)
    if dest.is_symlink() or hashlib.sha256(dest.read_bytes()).hexdigest()!=h:raise ValueError("Media integrity mismatch")
    try:meta=inspect(dest)
    except Exception:
        # Preserve bytes as unverified evidence, not as trusted analysis input.
        raise
    return {"filename":dest.name,"sha256":h,"mimetype":mime,"status":"local_verified"},meta
def resolve(db,meta):
    h=meta.get("sha256","");fn=meta.get("filename","")
    if not re.fullmatch("[a-f0-9]{64}",h) or fn not in (h+".png",h+".jpg") or meta.get("status")!="local_verified":raise ValueError("Invalid media reference")
    p=media_dir(db)/fn
    if not p.is_file() or p.is_symlink() or p.stat().st_size>MAX_BYTES or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError("Media missing or modified")
    return p

def waha_path(url,base,session=None):
    u=urllib.parse.urlsplit(url);b=urllib.parse.urlsplit(base)
    pattern=r"/api/files/"+("(?:%s/)?"%re.escape(session) if session and re.fullmatch("[A-Za-z0-9_-]+",session) else "")+r"[A-Za-z0-9_.@-]+"
    if u.scheme!='http' or u.hostname not in ('localhost','127.0.0.1','::1') or u.port!=b.port or u.username or u.password or u.query or u.fragment or not re.fullmatch(pattern,u.path) or '..' in u.path:raise ValueError('Untrusted WAHA media URL')
    return b.scheme+'://'+b.netloc+u.path

def fetch_waha_image(db,cfg,m):
    if not cfg.get('live_access_enabled') or not cfg.get('permission_reference') or not cfg.get('download_posters'):raise PermissionError('Media access disabled')
    from .collector import NoRedirect
    url=waha_path(m['url'],cfg['waha_base'],cfg.get('waha_session'))
    key=os.environ.get('RADAR_WAHA_API_KEY')
    if not key:raise PermissionError('Private API key required')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(url,headers={'X-Api-Key':key})
    with opener.open(req,timeout=20) as r:
        raw=r.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES:raise ValueError('Media too large')
    with tempfile.TemporaryDirectory(prefix='radar-media-') as t:
        p=Path(t)/'input';p.write_bytes(raw);meta,_=attach(db,p)
    return meta

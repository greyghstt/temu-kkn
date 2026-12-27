"""Manual normalized import and gated, read-only WAHA history adapter."""
import hashlib
import json
import os
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone

MAX_BODY=100_000
MAX_RESPONSE=8_000_000

def timestamp(value):
    if value is None:
        return None
    if isinstance(value,(int,float)) and not isinstance(value,bool):
        return datetime.fromtimestamp(value,timezone.utc).isoformat()
    if not isinstance(value,str):
        raise ValueError("Invalid timestamp")
    d=datetime.fromisoformat(value.replace("Z","+00:00"))
    if d.tzinfo is None:
        raise ValueError("Timestamp requires timezone")
    return d.astimezone(timezone.utc).isoformat()

def normalize(row,cfg,provenance="manual"):
    if not isinstance(row,dict) or row.get("source_key")!=cfg["source_key"]:
        raise ValueError("Source not allowlisted")
    if row.get("source_url") not in (None,cfg["channel_url"]):
        raise ValueError("Unexpected source URL")
    body=row.get("body","")
    if not isinstance(body,str) or len(body)>MAX_BODY:
        raise ValueError("Invalid body")
    media=row.get("media",[])
    if not isinstance(media,list) or len(media)>20:
        raise ValueError("Invalid media")
    safe=[]
    for m in media:
        if not isinstance(m,dict):
            raise ValueError("Invalid media entry")
        clean={k:m[k] for k in ("mimetype","filename","sha256","status") if k in m}
        if any(not isinstance(v,str) or len(v)>512 for v in clean.values()):
            raise ValueError("Invalid media metadata")
        safe.append(clean)
    withdrawn=row.get("withdrawn",False)
    if not isinstance(withdrawn,bool):
        raise ValueError("Invalid withdrawal")
    if not body.strip() and not safe and not withdrawn:
        raise ValueError("Empty post")
    eid=row.get("external_id")
    if eid is not None and (not isinstance(eid,str) or not eid.strip() or len(eid)>512):
        raise ValueError("Invalid post ID")
    published=timestamp(row.get("published_at"))
    if not eid:
        payload=json.dumps([body,safe,published],sort_keys=True,ensure_ascii=False)
        eid="hash:"+hashlib.sha256(payload.encode()).hexdigest()
    return dict(source_key=cfg["source_key"],external_id=eid,body=body,media=safe,
                published_at=published,source_url=cfg["channel_url"],provenance=provenance,
                withdrawn=withdrawn)

def read_jsonl(path,cfg,provenance="manual"):
    with open(path,encoding="utf-8") as f:
        for line in f:
            if len(line)>MAX_BODY*2:
                raise ValueError("Line too large")
            if line.strip():
                yield normalize(json.loads(line),cfg,provenance)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

class Waha:
    def __init__(self,cfg,transport=None,media_handler=None):
        self.cfg=cfg
        self.transport=transport or self._get
        self.media_handler=media_handler
        self.cid=cfg.get("channel_id")
        base=urllib.parse.urlsplit(cfg["waha_base"])
        if not cfg.get("live_access_enabled") or not cfg.get("permission_reference"):
            raise PermissionError("Live access disabled; permission and binding required")
        if not isinstance(self.cid,str) or not re.fullmatch(r"[0-9]+@newsletter",self.cid):
            raise ValueError("Verified newsletter ID required")
        if base.scheme!="http" or base.hostname not in ("127.0.0.1","localhost","::1") or base.username or base.password or base.path not in ("","/") or base.query or base.fragment:
            raise ValueError("Only local WAHA endpoint allowed")
        if not re.fullmatch(r"[A-Za-z0-9_-]+",cfg["waha_session"]):
            raise ValueError("Invalid session")
        self.base=cfg["waha_base"].rstrip("/")
        self.session=cfg["waha_session"]

    def _get(self,path,query,*,timeout=15):
        headers={"Accept":"application/json"}
        key=os.environ.get("RADAR_WAHA_API_KEY")
        if key:
            headers["X-Api-Key"]=key
        req=urllib.request.Request(self.base+path+"?"+urllib.parse.urlencode(query),headers=headers)
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open(req,timeout=timeout) as r:
            raw=r.read(MAX_RESPONSE+1)
            if len(raw)>MAX_RESPONSE:
                raise ValueError("Oversized response")
            return json.loads(raw)

    def verify_binding(self):
        invite=self.cfg["channel_url"].rstrip("/").rsplit("/",1)[-1]
        meta=self.transport("/api/"+self.session+"/channels/"+urllib.parse.quote(invite,safe=""),{})
        if not isinstance(meta,dict) or meta.get("id")!=self.cid:
            raise ValueError("Channel invite binding mismatch")

    def message(self,row,provenance="waha_history"):
        if not isinstance(row,dict) or row.get("from")!=self.cid:
            raise ValueError("Unexpected sender/channel")
        eid=row.get("id")
        if not isinstance(eid,str) or not eid:
            raise ValueError("Missing WAHA message ID")
        media=[]
        if row.get("hasMedia"):
            m=row.get("media") or {}
            if not isinstance(m,dict):
                raise ValueError("Invalid WAHA media")
            media=[{"status":"metadata_only",**{k:m[k] for k in ("mimetype","filename") if isinstance(m.get(k),str)}}]
            if self.media_handler and self.cfg.get('download_posters') and m.get('mimetype') in ('image/png','image/jpeg') and m.get('url'):
                try:media=[self.media_handler(m)]
                except Exception:media[0]['status']='download_failed'
        return normalize(dict(source_key=self.cfg["source_key"],external_id=eid,
            body=row.get("body") or "",published_at=row.get("timestamp"),media=media),self.cfg,provenance)

    def event(self,envelope):
        # Offline decoder; no HTTP receiver is installed or activated.
        if not isinstance(envelope,dict) or envelope.get("session")!=self.session or envelope.get("event") not in ("message","message.any"):
            raise ValueError("Unexpected event/session")
        return self.message(envelope.get("payload"),"waha_event")

    def history(self,limit=50,pages=2):
        if not 1<=limit<=100 or not 1<=pages<=10:
            raise ValueError("Bounded pagination required")
        # Verify the invite binding against the configured exact newsletter ID before ingest.
        self.verify_binding()
        # NOWEB store history is empty for a newly linked session; the channel
        # preview endpoint returns the latest posts for the exact invite code.
        invite=self.cfg["channel_url"].rstrip("/").rsplit("/",1)[-1]
        path="/api/"+self.session+"/channels/"+urllib.parse.quote(invite,safe="")+"/messages/preview"
        data=self.transport(path,{"limit":min(300,limit*pages),"downloadMedia":"true" if self.media_handler and self.cfg.get('download_posters') else "false"})
        if not isinstance(data,list):
            raise ValueError("Unexpected history response")
        seen=set()
        for row in data:
            msg=row.get("message") if isinstance(row,dict) else None
            if msg is None:
                continue
            if not (msg.get("body") or "").strip() and not msg.get("hasMedia"):
                continue
            normalized=self.message(msg,"waha_preview")
            eid=normalized["external_id"]
            if eid in seen:
                continue
            seen.add(eid)
            yield normalized

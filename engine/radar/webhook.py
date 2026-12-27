"""Gated receiver for signed WAHA events. No service installed or started."""
import argparse,fcntl,hashlib,hmac,json,os
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from .collector import Waha
from .store import connect,ingest
MAX=512_000
def verify(raw,signature,algorithm,secret):
    return bool(secret and algorithm=="sha512" and isinstance(signature,str) and hmac.compare_digest(hmac.new(secret.encode(),raw,hashlib.sha512).hexdigest(),signature.lower()))
def event_item(raw,signature,algorithm,secret,adapter):
    if len(raw)>MAX or not verify(raw,signature,algorithm,secret):raise PermissionError("Invalid webhook signature")
    obj=json.loads(raw)
    if not isinstance(obj,dict) or obj.get("session")!=adapter.session:return None
    if obj.get("event") not in ("message","message.any"):return None
    payload=obj.get("payload")
    if not isinstance(payload,dict) or payload.get("from")!=adapter.cid:return None
    return adapter.event(obj)
def main():
    os.umask(0o077)
    p=argparse.ArgumentParser();p.add_argument("--config",default="config/local.json");p.add_argument("--db",default="data/radar.sqlite");p.add_argument("--port",type=int,default=8766);a=p.parse_args()
    cfg=json.loads(Path(a.config).read_text())
    if cfg.get("channel_url")!="https://whatsapp.com/channel/0029VajYaU9GJP8KVCMyoO2D":raise PermissionError("Unexpected source")
    from .media import fetch_waha_image
    adapter=Waha(cfg,media_handler=lambda m:fetch_waha_image(a.db,cfg,m));adapter.verify_binding()
    secret=os.environ.get("RADAR_WAHA_WEBHOOK_SECRET","")
    if len(secret)<32:raise PermissionError("Private webhook secret required")
    db=Path(a.db)
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if self.path!="/webhook":self.send_error(404);return
            try:
                n=int(self.headers.get("Content-Length","0"))
                if not 0<n<=MAX:self.send_error(413);return
                raw=self.rfile.read(n)
                item=event_item(raw,self.headers.get("X-Webhook-Hmac"),self.headers.get("X-Webhook-Hmac-Algorithm"),secret,adapter)
                if item is not None:
                    with open(str(db)+".lock","a") as lock:
                        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                        c=connect(db,cfg)
                        try:ingest(c,cfg,[item],"event_unverified_coverage")
                        finally:c.close()
                self.send_response(204);self.end_headers()
            except PermissionError:self.send_error(403)
            except BlockingIOError:self.send_error(503)
            except Exception:self.send_error(400)
        def log_message(self,*args):pass
    ThreadingHTTPServer(("127.0.0.1",a.port),Handler).serve_forever()
if __name__=="__main__":main()

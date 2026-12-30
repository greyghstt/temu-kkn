"""Durable analysis/outbox; all external delivery opt-in, exact Telegram topic."""
import json
import hashlib
import os
import sqlite3
import urllib.request
import urllib.error
from datetime import datetime,timedelta,timezone,date
from pathlib import Path
from .store import now,canonical
from .intelligence import classify,opencode_model,vision_model,today,VERSION
from . import media
from . import kkn_context

DDL="""
CREATE TABLE IF NOT EXISTS analyses(
 queue_id INTEGER PRIMARY KEY REFERENCES analysis_queue(id),
 result TEXT NOT NULL, evaluated_at TEXT NOT NULL, version TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox(
 event_key TEXT PRIMARY KEY, queue_id INTEGER REFERENCES analysis_queue(id),
 body TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
 attempts INTEGER NOT NULL DEFAULT 0, next_at TEXT, message_id TEXT, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS shortlist(
 source_key TEXT NOT NULL, external_id TEXT NOT NULL, state TEXT NOT NULL,
 PRIMARY KEY(source_key,external_id), FOREIGN KEY(source_key,external_id) REFERENCES posts(source_key,external_id)
);
CREATE TABLE IF NOT EXISTS worker_errors(
 queue_id INTEGER PRIMARY KEY REFERENCES analysis_queue(id), reason TEXT NOT NULL, retry_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS model_attempts(id INTEGER PRIMARY KEY, called_at TEXT NOT NULL, kind TEXT NOT NULL);
"""
def init(c):
    c.executescript(DDL);c.commit()

def active_rows(c):
    return c.execute("""SELECT q.id,q.external_id,q.source_key,r.body,r.withdrawn,r.source_url,
    r.provenance,a.result FROM analysis_queue q JOIN posts p ON p.source_key=q.source_key AND p.external_id=q.external_id AND p.current_hash=q.revision_hash
    JOIN revisions r ON r.source_key=q.source_key AND r.external_id=q.external_id AND r.revision_hash=q.revision_hash JOIN analyses a ON a.queue_id=q.id""").fetchall()

def report(a,r,registry=None):
    label={"high":"COCOK","urgent_review":"CEK SEGERA","potential":"POTENSIAL","review":"PERLU VERIFIKASI","archive":"ARSIP"}[a["tier"]]
    lines=[f"[{label}] {a['team'] or 'Pengumuman KKN'}",
       f"Periode: {a['period'] or '?'} / {a['year'] or '?'}",
       f"Lokasi: {a['location'] or 'Belum diketahui'}",
       f"Deadline: {a['deadline'] or 'Belum diketahui'} (tanggal sumber)",
       f"Eligibility: {a['eligibility']} | kelengkapan: {a['coverage']}%",
       "Divisi: "+(", ".join(a["roles"]) if a["roles"] else "Belum diketahui"),
       "Catatan: "+("; ".join(a["reasons"]) or "Periksa syarat resmi sebelum daftar"),
       "Kata kunci: "+(", ".join(a["skill_matches"]) or "—"),
       "Link yang tercantum di sumber (belum diverifikasi): "+(", ".join(a["links"]) or "—"),
       "Sumber: "+str(r["source_url"])+" | ID: "+str(r["external_id"])]
    lines.extend(kkn_context.report_context(registry,a,r))
    if a.get("poster_notes"):lines.append("Poster (hasil pembacaan teks, perlu verifikasi): "+"; ".join(a["poster_notes"])[:600])
    if a.get("qr_links"):lines.append("QR dari poster (belum diverifikasi): "+", ".join(a["qr_links"])[:500])
    if a.get("poster_unavailable"):lines.append("Media belum lengkap / belum dapat diverifikasi.")
    if a.get("match_range"):lines.append("Rentang kecocokan indikatif: "+str(a["match_range"][0])+"–"+str(a["match_range"][1])+"% (bukan probabilitas diterima)")
    if a["mode"]=="rules":lines.append("Analisis aturan awal; belum ditinjau AI.")
    return "\n".join(lines)[:3800]

def enqueue(c,key,qid,body):
    return c.execute("INSERT OR IGNORE INTO outbox(event_key,queue_id,body,created_at) VALUES(?,?,?,?)",(key,qid,body,now())).rowcount

def analyze(c,cfg,limit=30,use_hermes=False,as_of=None,notify=False,model=None,db_path=None):
    if not 1<=limit<=100:raise ValueError("Invalid batch size")
    init(c); added=errors=0;registry=kkn_context.optional() if notify else None
    def claim(kind):
        with c:c.execute('INSERT INTO model_attempts(called_at,kind) VALUES(?,?)',(now(),kind))
    # Serialize via CLI flock, recheck state transactionally before writing.
    rows=c.execute("""SELECT q.*,r.body,r.withdrawn,r.provenance,r.source_url,r.media_json,r.published_at,p.current_hash
      FROM analysis_queue q JOIN revisions r USING(source_key,external_id,revision_hash)
      JOIN posts p USING(source_key,external_id) LEFT JOIN worker_errors e ON e.queue_id=q.id
      WHERE q.state IN ('pending','retry') AND (e.retry_at IS NULL OR e.retry_at<=?) ORDER BY q.id LIMIT ?""",(now(),limit)).fetchall()
    for r in rows:
        try:
            if r["current_hash"]!=r["revision_hash"]:
                with c:c.execute("UPDATE analysis_queue SET state='superseded' WHERE id=?",(r["id"],))
                continue
            if use_hermes:claim('text')
            try:
                a=classify(r["body"],r["withdrawn"],cfg,as_of,model or (opencode_model if use_hermes else None),published_at=r["published_at"])
            except (RuntimeError,ValueError):
                if not use_hermes or model is not None:raise
                # Capture known source facts even if both providers fail.
                # The team profile worker enriches the same revision later.
                a=classify(r["body"],r["withdrawn"],cfg,as_of,published_at=r["published_at"])
                a["mode"]="rules-provider-deferred"

            a.update(poster_notes=[],qr_links=[],poster_unavailable=False)
            for m in json.loads(r['media_json'])[:2]:
                try:
                    if not db_path:raise ValueError('No local media path')
                    path=media.resolve(db_path,m);info=media.inspect(path)
                    a['qr_links'] += [v for v in info['qr_values'] if v.startswith(('https://','http://'))]
                    if use_hermes:claim('vision');a['poster_notes'].append(vision_model(path))
                    else:a['poster_unavailable']=True
                except Exception:a['poster_unavailable']=True
            if a['poster_unavailable'] and a['tier']=='high':a['tier']='review'
            with c:
                c.execute("INSERT OR REPLACE INTO analyses VALUES(?,?,?,?)",(r["id"],canonical(a),now(),VERSION))
                c.execute("UPDATE analysis_queue SET state='done',attempts=attempts+1 WHERE id=?",(r["id"],))
                c.execute("DELETE FROM worker_errors WHERE queue_id=?",(r["id"],))
                # Never send stale unsent revisions after a correction.
                c.execute("""UPDATE outbox SET state='superseded' WHERE state='pending' AND queue_id IN
                    (SELECT id FROM analysis_queue WHERE source_key=? AND external_id=? AND id<>?)""",(r["source_key"],r["external_id"],r["id"]))
                if notify and r["provenance"]!="fixture":
                    old=c.execute("SELECT 1 FROM outbox o JOIN analysis_queue q ON q.id=o.queue_id WHERE q.source_key=? AND q.external_id=? AND o.state='sent' LIMIT 1",(r["source_key"],r["external_id"])).fetchone()
                    if a["tier"] in ("high","urgent_review") or old:
                        prefix="KOREKSI / PEMBARUAN\n" if old else ""
                        enqueue(c,"alert:"+r['source_key']+":"+r['revision_hash'],r["id"],prefix+report(a,r,registry))
            added+=1
        except Exception as e:
            with c:
                n=r["attempts"]+1
                c.execute("UPDATE analysis_queue SET state=?,attempts=? WHERE id=?",("dead" if n>=5 else "retry",n,r["id"]))
                c.execute("INSERT OR REPLACE INTO worker_errors VALUES(?,?,?)",(r["id"],type(e).__name__,(datetime.now(timezone.utc)+timedelta(minutes=min(60,2**n))).isoformat()))
            errors+=1
    return {"analyzed":added,"errors":errors}

def digest(c,cfg,as_of=None,queue=False):
    init(c);d=as_of or today(); cand=[];seen=set();registry=kkn_context.optional()
    rank={"high":0,"urgent_review":1,"potential":2,"review":3}
    for r in active_rows(c):
        if r["provenance"]=="fixture" and queue:continue
        a=json.loads(r["result"])
        key=hashlib.sha256(' '.join(r['body'].split()).encode()).hexdigest()
        if key in seen and r['body'].strip():continue
        seen.add(key)
        if a["deadline"] and date.fromisoformat(a["deadline"])<d:continue
        if a["tier"]!="archive":
            cand.append((rank.get(a["tier"],9),a["deadline"] or "9999-12-31",-int(a.get("coverage") or 0),report(a,r,registry)))
    cand.sort(key=lambda x:(x[0],x[1],x[2]))
    lines=[x[3] for x in cand[:15]]
    if len(cand)>15:
        lines.append(f"...dan {len(cand)-15} pengumuman aktif lain tidak ditampilkan di digest ini agar tidak membanjiri. Minta daftar lengkap ke Radar bila perlu.")
    chunks=[]
    for line in lines:
        if not chunks or len(chunks[-1])+len(line)+2>3800:chunks.append("Ringkasan KKN "+d.isoformat()+"\n\n"+line[:3650])
        else:chunks[-1]+="\n\n"+line
    if queue:
        with c:
            for i,chunk in enumerate(chunks):enqueue(c,f"digest:{d}:{i}",None,chunk)
    return chunks

def mark(c,source,eid,state):
    if state not in ("interested","applied","skip"):raise ValueError("Invalid shortlist state")
    init(c)
    with c:c.execute("INSERT OR REPLACE INTO shortlist VALUES(?,?,?)",(source,eid,state))

def reminders(c,as_of=None,queue=False):
    init(c);d=as_of or today();out=[];registry=kkn_context.optional()
    for r in active_rows(c):
        if r["provenance"]=="fixture" and queue:continue
        s=c.execute("SELECT state FROM shortlist WHERE source_key=? AND external_id=?",(r["source_key"],r["external_id"])).fetchone()
        a=json.loads(r["result"])
        if s and s[0]=="interested" and a["tier"]!="archive" and a["deadline"] and date.fromisoformat(a["deadline"])==d+timedelta(days=1):
            body="PENGINGAT H-1 (tanggal, jam belum diketahui)\n"+report(a,r,registry)
            out.append(body)
            if queue:
                with c:enqueue(c,f"reminder:{r['id']}:{a['deadline']}",r["id"],body[:4000])
    return out

def destination(cfg):
    d=cfg["delivery"]
    if not d.get("enabled") or d.get("mode")!="existing_hermes_topic" or not d.get("verified_topic"):
        raise PermissionError("Verified Telegram topic not enabled")
    chat=d.get("chat_id");thread=d.get("thread_id")
    if type(chat) is not int or chat<=0 or type(thread) is not int or thread<=0:raise ValueError("Expected private DM and topic ID")
    return chat,thread

def telegram_send(cfg,body):
    chat,thread=destination(cfg)
    # Read existing secret privately, no token in command args or logs.
    token=os.environ.get("RADAR_TELEGRAM_BOT_TOKEN")
    if not token:raise PermissionError("Token not supplied through private environment")
    data=json.dumps({"chat_id":chat,"message_thread_id":thread,"text":body[:4000],"link_preview_options":{"is_disabled":True}}).encode()
    req=urllib.request.Request("https://api.telegram.org/bot"+token+"/sendMessage",data=data,headers={"Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=15) as res:obj=json.load(res)
    except urllib.error.HTTPError as e:
        if e.code==429:
            try:retry=int(json.load(e).get("parameters",{}).get("retry_after",60))
            except Exception:retry=60
            return ("retry",max(1,min(retry,3600)))
        if 400<=e.code<500:return ("rejected",e.code)
        return ("ambiguous",None)
    except Exception:return ("ambiguous",None)
    if obj.get("ok") and obj.get("result",{}).get("chat",{}).get("id")==chat and obj["result"].get("message_thread_id")==thread:
        return ("sent",obj["result"]["message_id"])
    return ("ambiguous",None)

def deliver(c,cfg,sender=None,limit=20):
    destination(cfg);init(c);sent=0
    # A crash mid-send is ambiguous, never blind replay.
    with c:c.execute("UPDATE outbox SET state='ambiguous' WHERE state='sending'")
    for r in c.execute("SELECT * FROM outbox WHERE state='pending' AND (next_at IS NULL OR next_at<=?) ORDER BY created_at LIMIT ?",(now(),limit)).fetchall():
        with c:c.execute("UPDATE outbox SET state='sending',attempts=attempts+1 WHERE event_key=?",(r["event_key"],))
        try:status,value=(sender or telegram_send)(cfg,r["body"])
        except Exception:status,value="ambiguous",None
        if status not in ("sent","retry","ambiguous","rejected"):status,value="ambiguous",None
        next_at=(datetime.now(timezone.utc)+timedelta(seconds=value)).isoformat() if status=="retry" else None
        state=("pending" if r["attempts"]<4 else "rejected") if status=="retry" else status
        with c:c.execute("UPDATE outbox SET state=?,next_at=?,message_id=? WHERE event_key=?",(state,next_at,str(value) if status=="sent" else None,r["event_key"]))
        sent+=int(status=="sent")
    return {"sent":sent}

def health(c,cfg):
    init(c); src=dict(c.execute("SELECT * FROM sources").fetchone())
    queue=dict(c.execute("SELECT state,count(*) FROM analysis_queue GROUP BY state"));outbox=dict(c.execute("SELECT state,count(*) FROM outbox GROUP BY state"));issues=[]
    last=[dict(x) for x in c.execute("SELECT id,status,finished FROM runs ORDER BY id DESC LIMIT 1")]
    if cfg.get("live_access_enabled"):
        if not src['last_success'] or datetime.now(timezone.utc)-datetime.fromisoformat(src['last_success'])>timedelta(minutes=45):issues.append("source_stale")
        if last and last[0]['status']!='ok':issues.append("last_ingest_failed")
    if queue.get('dead') or queue.get('retry'):issues.append('analysis_errors')
    if outbox.get('ambiguous') or outbox.get('rejected'):issues.append('delivery_needs_review')
    registry=kkn_context.optional()
    return {"live_enabled":bool(cfg.get("live_access_enabled")),"delivery_enabled":bool(cfg["delivery"].get("enabled")),"source":src,"queue":queue,"outbox":outbox,"last_run":last,"issues":issues,"status":"paused" if not cfg.get('live_access_enabled') else ('degraded' if issues else 'healthy'),"canonical_integration":{"status":"available" if registry is not None else "unavailable","units":len(registry.units) if registry is not None else None}}

def backup(c,path):
    path=Path(path)
    if path.exists():raise FileExistsError("Backup destination exists")
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    b=sqlite3.connect(path)
    try:c.backup(b);assert b.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
    finally:b.close()
    os.chmod(path,0o600)

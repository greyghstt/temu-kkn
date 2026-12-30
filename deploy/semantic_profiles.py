#!/usr/bin/env python3
"""Incremental private team-level AI consolidation; no model calls in the web build."""
import argparse, concurrent.futures, fcntl, json, os, sqlite3, sys, tempfile, time, threading
from collections import defaultdict
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(PROJECT/'src'))
sys.path.insert(0,str(PROJECT/'engine' if (PROJECT/'engine/radar').is_dir() else Path.home()/'projects/grey-kkn-radar'))
from export_data import export
from semantic import CACHE,SCHEMA,INSTRUCTION,cached,fingerprint,load_sources,read_json,validate,open_store,save_record,COMPACT_INSTRUCTION,expand_compact,apply as apply_semantic,merge_groups,retry_provider,bind_inputs,text_route
from radar.opencode_bridge import ask

def export_with_retry(db_path):
    """WAL may be unavailable briefly during concurrent source refresh.
    Keep the source read-only; never use immutable=1 on a live database.
    """
    for delay in (1,3,7,15,30,0):
        try:return export(db_path)
        except sqlite3.OperationalError as exc:
            transient=any(x in str(exc).casefold() for x in ("unable to open database file","database is locked","readonly database"))
            if not delay or not transient:raise
            print(f"source database temporarily unavailable; retry in {delay}s",flush=True)
            time.sleep(delay)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--db',type=Path,required=True)
    ap.add_argument('--ids',nargs='*')
    ap.add_argument('--workers',type=int,default=3)
    ap.add_argument('--provider',choices=['routerplus','vansrouter'],default='routerplus')
    ap.add_argument('--output-cache',type=Path)
    ap.add_argument('--identity-only',action='store_true')
    ap.add_argument('--retry-only',action='store_true')
    ap.add_argument('--fallback',action='store_true',help='Alternate Luna and DeepSeek after a deferred failure')
    ap.add_argument('--limit',type=int,default=0)
    ap.add_argument('--export-cache',type=Path)
    ap.add_argument('--effort',choices=['low','medium','high','max'],default='high')
    args=ap.parse_args()
    root=args.db.resolve().parent
    os.umask(0o077)
    cache=args.output_cache or root/CACHE;cache.mkdir(mode=0o700,exist_ok=True)
    lock=(cache/(".identity.lock" if args.identity_only else ".worker.lock")).open("a")
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: lock.close(); return 0
    if args.output_cache is None:
        with open_store(root) as db:
            retries={r[0]:r[1:] for r in db.execute("SELECT team_id,fingerprint,attempts,next_at,reason FROM retries")}
        # Import verified pilot records (legacy cache), not raw sources.
        for path in cache.glob("*.json"):
            record=read_json(path)
            if record.get("schema")==SCHEMA and record.get("profile") and record.get("fingerprint") and len(path.stem)==10:save_record(root,path.stem,record)
    else:retries={}

    if args.export_cache and args.export_cache.is_file():
        data=read_json(args.export_cache)
    else:
        data=export_with_retry(args.db)
        if args.export_cache:
            fd=os.open(args.export_cache,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
            with os.fdopen(fd,'w') as f:json.dump(data,f,ensure_ascii=False)
    archive_path=root/'vision/archive.sqlite'
    archive=sqlite3.connect(archive_path.as_uri()+'?mode=ro',uri=True) if archive_path.is_file() else None
    ledger=read_json(root/'guidebooks/sources.json')
    posters=read_json(root/'vision/posters.json')
    bind_inputs(data['items'],archive,ledger)
    groups=defaultdict(list)
    for i in data['items']:groups[i['latestId']].append(i)
    for g in groups.values():g.sort(key=lambda i:i.get('publishedAt') or '',reverse=True)
    # Identity first, then exact canonical grouping; analyze all sources from
    # one confirmed team together rather than repeated single announcements.
    pre_sizes={uid:len(g) for uid,g in groups.items()}
    canonical_ids=set()
    if not args.identity_only:
        for group in groups.values():apply_semantic(group,root,identity_context=(archive,ledger,posters))
        groups=merge_groups(groups)
        canonical_ids={uid for uid,g in groups.items() if len(g)>pre_sizes.get(uid,0)}
    def cache_key(uid):
        return ("identity:" if args.identity_only else "canonical:" if uid in canonical_ids else "")+uid
    def get_cached(uid,g):
        return cached(g,root,args.identity_only,canonical=uid in canonical_ids)
    todo=[]
    routes={}
    for uid,g in groups.items():
        if g[0].get('year')!=2027 or (args.ids and not any(i['id'] in args.ids for i in g)):continue
        if args.output_cache is None and (get_cached(uid,g) is not None or (args.identity_only and cached(g,root) is not None)):continue
        retry=retries.get(cache_key(uid))
        if args.retry_only and not (retry and retry[0]==fingerprint(g)):continue
        if retry and retry[0]==fingerprint(g) and retry[2]>time.time():continue
        sources=load_sources(g,root,archive,ledger,posters)
        if not sources:continue
        if args.identity_only:
            # Keep complete announcements and early/explicit identity or
            # schedule pages. For long guides use only relevant page excerpts.
            reduced={}
            for k,v in sources.items():
                if k.startswith("post:") or (k.startswith("page:") and (k.endswith((":1",":2",":3")) or any(w in v.casefold() for w in ("timeline","jadwal","pendaftaran","lokasi","extended")))):
                    reduced[k]=v[:4200]
            if reduced:sources=reduced
        reason=retry[3] if retry and retry[0]==fingerprint(g) else None
        routes[uid]=text_route(args.provider,sum(len(v) for v in sources.values()),reason) if args.fallback else args.provider
        todo.append((uid,g,sources))
    if archive:archive.close()
    todo.sort(key=lambda t:(t[1][0].get('status')!='open', not bool(retries.get(cache_key(t[0]))), -len(t[2]), t[0]))
    if args.limit:todo=todo[:args.limit]
    print(f'pending={len(todo)} groups={len(groups)}',flush=True)
    batches=[]
    # Do not mix providers or retry batches with new requests. A failed
    # group is retried singly after its persisted cooldown.
    for provider in dict.fromkeys(routes[uid] for uid,_,_ in todo):
        batch=[];size=0
        for entry in todo:
            uid,g,_=entry
            if routes[uid]!=provider:continue
            retry=retries.get(cache_key(uid))
            if args.retry_only or (args.fallback and retry and retry[0]==fingerprint(g)):
                if batch:batches.append((provider,batch));batch=[];size=0
                batches.append((provider,[entry]))
                continue
            n=sum(len(v) for v in entry[2].values())
            if batch and (len(batch)>=(5 if args.identity_only else (4 if provider=="vansrouter" else 3)) or size+n>(24000 if args.identity_only else (9000 if provider=="vansrouter" else 18000))):
                batches.append((provider,batch));batch=[];size=0
            batch.append(entry);size+=n
        if batch:batches.append((provider,batch))
    order={uid:i for i,(uid,_,_) in enumerate(todo)}
    batches.sort(key=lambda pair:min(order[uid] for uid,_,_ in pair[1]))
    def defer(uid,g,reason,provider):
        fp=fingerprint(g);uid=cache_key(uid);retry=retries.get(uid);n=(retry[1]+1 if retry and retry[0]==fp else 1)
        with open_store(root) as db:db.execute("INSERT OR REPLACE INTO retries VALUES(?,?,?,?,?)",(uid,fp,n,int(time.time()+max(900 if reason=="rate_limit" else 0,min(3600,60*2**min(n,6)))),provider+":"+reason))
    blocked_providers=set()
    blocked_lock=threading.Lock()
    def run(provider,batch):
        with blocked_lock:blocked=provider in blocked_providers
        if blocked:
            # Existing cooldown: don't waste API requests. Persist alternate-route retry.
            if args.output_cache is None:
                for uid,g,_ in batch:defer(uid,g,"rate_limit",provider)
            return 0,len(batch),"provider cooldown",provider
        payload=[{'id':uid,'published':{i['id']:i.get('publishedAt') for i in g},'sources':sources} for uid,g,sources in batch]
        try:
            prompt=INSTRUCTION if not args.identity_only else """Ekstrak identitas tim dan jadwal pendaftaran dari sumber. JSON ringkas tanpa Markdown: {"profiles":[{"id":"ID","name":{"text":"nama asli tim","ref":"ID sumber","quote":"kutipan persis yang menyebut nama"},"location":{"text":"lokasi sesuai sumber","ref":"ID sumber","quote":"kutipan persis"},"schedule":[{"text":"jadwal pendaftaran/extend","ref":"ID sumber","quote":"kutipan persis label dan tanggal"}]}]}. Gunakan null jika nama/lokasi tidak diketahui; schedule [] jika tidak ada. Bukan sapaan, nama prodi, judul persyaratan, atau slogan. Jangan mengarang. Jika ada perpanjangan dalam pesan lebih baru, gunakan itu. Maksimal 2 schedule per tim."""
            compact=False
            if compact:prompt=COMPACT_INSTRUCTION
            result=ask(prompt,payload,effort=args.effort,timeout=150 if args.identity_only else 240,provider_id=provider)
            profiles={p.get('id'):p for p in result.get('profiles',[]) if isinstance(p,dict)}
            count=0
            for uid,g,sources in batch:
                if uid not in profiles:continue
                p=validate(expand_compact(profiles[uid]) if compact else profiles[uid],sources)
                substantive=any(p.get(k) for k in ("summary","theme","requirements","documents","costs","programs","schedule","eligibility","divisions"))
                if not any(p.values()):continue
                # Rich documents with only identity are not a complete profile.
                if not args.identity_only and not substantive and sum(len(v) for v in sources.values())>1000:
                    continue
                record={'schema':SCHEMA,'fingerprint':fingerprint(g),'profile':p,'model':('routerplus/deepseek-flash-1214#'+args.effort if provider=='routerplus' else 'vansrouter/gpt-6-luna'),'time':int(time.time())}
                if args.output_cache:
                    fd,tmp=tempfile.mkstemp(dir=cache,prefix='.profile-')
                    with os.fdopen(fd,'w') as file:json.dump(record,file,ensure_ascii=False)
                    os.replace(tmp,cache/(uid+'.json'))
                else:save_record(root,uid,record,args.identity_only,canonical=uid in canonical_ids)
                count+=1
            if args.output_cache is None:
                for uid,g,_ in batch:
                    if get_cached(uid,g) is None:defer(uid,g,"invalid_or_missing",provider)
            return count,len(batch),None,provider
        except Exception as e:
            msg=str(e).casefold()
            reason="rate_limit" if any(x in msg for x in ("429","rate limit","quota","too many requests")) else "timeout" if "timed out" in msg else "invalid_json" if "json" in msg else type(e).__name__
            if reason=="rate_limit":
                with blocked_lock:blocked_providers.add(provider)
            if args.output_cache is None:
                for uid,g,_ in batch:
                    if get_cached(uid,g) is None:defer(uid,g,reason,provider)
            return 0,len(batch),type(e).__name__+': '+str(e)[:160],provider
    ok=failed=0
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(args.workers,3))) as pool:
        for fut in concurrent.futures.as_completed([pool.submit(run,p,b) for p,b in batches]):
            n,total,error,provider=fut.result();ok+=n;failed+=total-n
            print(f'provider={provider} complete={ok} failed={failed} total={len(todo)}'+(f' error={error}' if error else ''),flush=True)
    lock.close()
    return 1 if failed else 0
if __name__=='__main__':raise SystemExit(main())

def _facts(i):
 o={}
 for k,rs in (("poster",i.get("posterFacts") or []),("guide",i.get("guideFacts") or [])):
  for x in rs:
   t=str(x.get("topic") or "").strip();s=str(x.get("text") or "").strip()
   if t and s:
    b=o.setdefault(t.casefold(),{"l":t,"r":[],"s":set()});n=" ".join(s.casefold().split())
    if n not in b["s"]:b["s"].add(n);b["r"].append((k,x))
 return o
def _fl(rs,e):
 return '<ul class="facts">'+"".join(f"<li>{e(x.get('text'))}</li>" for _,x in rs)+"</ul>" if rs else ""
def _sec(s,t,b):return f'<section id="{s}"><h2>{t}</h2>{b}</section>'
def _dl(rs,e):return "<dl>"+"".join(f"<dt>{e(k)}</dt><dd>{e(v)}</dd>" for k,v in rs)+"</dl>"
def detail(i,ctx):
 c=ctx;e=c["e"];icon=c["icon"];day=c["day"];labels=c["labels"];save=c["save"];href=c["href"];ext=c["ext"];place=c["place"]
 groups=c.get("groups") or {};quote=c["quote"];base=c["BASE"];create_ics=c["create_ics"];J="".join
 g=i.get;id_=g("id");latest=g("latestId",id_);fresh=latest==id_;active=fresh and g("status")=="open" and g("year")==2027
 if active:create_ics(i)
 F=_facts(i);fl=lambda k:_fl(F.get(k,{}).get("r",[]),e)
 clock=" · "+g("deadlineAt")[11:16]+" WIB" if g("deadlineAt") else ""
 st=labels.get(g("status"),"Cek jadwal") if g("year")==2027 else "Arsip"
 due=("Mulai "+day(g("starts")) if g("status")=="future" else "Tenggat "+day(g("deadline"))+clock if g("deadline") else "Jadwal belum jelas")
 calendar_action=f'<a href="/oprec/{e(id_)}.ics" data-title="{e(i["title"])}" data-when="{e(i.get("deadlineAt") or i["deadline"])}" download>Kalender</a>' if active else ""
 head=('<a class="back" href="/">← Semua tim</a>'
  f'<article class="paper" data-team="{e(id_)}" data-start-date="{e(g("starts") or "")}" data-until="{e(g("deadlineAt") or ((g("deadline")+"T23:59:59+07:00") if g("deadline") else ""))}">'
  f'<div class="kicker"><span>{e(g("kindLabel"))} · {day(g("publishedAt"))}</span>{save(i)}</div>'
  f'<h1>{e(g("title"))}</h1><div class="place">{icon("pin")}{e(place(i))}</div>'
  f'<div class="due"><b>{e(st)}</b><span>{e(due)}</span>{calendar_action if active else ""}</div>'
  f'<div class="actions">{ext(g("applyUrl"),"Daftar","primary") if active else ("" if fresh else f"<a href=\"/oprec/{e(latest)}/\" class=\"primary\">Versi terbaru →</a>")}{ext(g("guideUrl"),"Panduan asli","secondary")}<button class="share">Salin tautan</button><a class="full" href="{e(href(i))}">Buka halaman ↗</a></div>'
  '<div class="switch"><a href="#ringkas">Ringkasan</a><a href="#jadwal">Jadwal</a><a href="#syarat">Syarat</a><a href="#panduan">Sumber</a><a href="#asli">Pengumuman</a></div>')
 lead=" · ".join(x for x in (place(i),("Periode "+str(g("period"))+" · " if g("period") else "")+str(g("year") or "Tahun belum jelas"),g("kindLabel")) if x)+"."
 lead+=(" Tenggat "+day(g("deadline"))+"." if g("deadline") else " Mulai "+day(g("starts"))+"." if g("starts") else " Jadwal belum jelas.")
 meta=[("Tema",g("theme"))] if g("theme") else []
 if g("clusters"):meta.append(("Klaster",", ".join(g("clusters"))))
 ring=_sec("ringkas","Ringkasan",f'<p class="lead">{e(lead)}</p>'+(_dl(meta,e) if meta else "")+'<p class="auto">Hasil otomatis. Konfirmasi syarat ke panitia.</p>')
 jr=[]
 if g("starts"):jr.append(("Mulai",day(g("starts"))))
 if g("deadline"):jr.append(("Tenggat",day(g("deadline"))+clock))
 if g("publishedAt"):jr.append(("Diterbitkan",day(g("publishedAt"))))
 if g("kindLabel"):jr.append(("Jenis",g("kindLabel")))
 jr.append(("Status",st))
 jf=fl("jadwal") or ("" if (g("deadline") or g("starts")) else "<p>Jadwal belum jelas.</p>")
 jadwal=_sec("jadwal","Jadwal",_dl(jr,e)+jf)
 syarat=_sec("syarat","Syarat",fl("syarat") or "<p>Belum tercantum.</p>")
 berkas=_sec("berkas","Berkas",fl("berkas") or "<p>Belum tercantum.</p>")
 ex=[p for p in (g("excludedPrograms") or []) if p];exs=set(ex)
 req=[p for p in (g("requiredPrograms") or []) if p and p not in exs]
 pref=[p for p in (g("preferredPrograms") or []) if p and p not in exs]
 progs=[p for p in (g("programs") or []) if p and p not in exs]
 oth=[p for p in progs if p not in set(req)|set(pref)]
 pr=[]
 if g("allPrograms"):pr.append(("Cakupan","Terbuka untuk semua prodi"))
 if req:pr.append(("Disebut dalam syarat",", ".join(req)))
 if pref:pr.append(("Diutamakan",", ".join(pref)))
 if oth and not g("allPrograms"):pr.append(("Program studi",", ".join(oth)))
 if not g("allPrograms") and not req and not pref and not oth:pr.append(("Program studi","Belum disebutkan"))
 if ex:pr.append(("Pengecualian",", ".join(ex)))
 prodi=_sec("prodi","Prodi",_dl(pr,e)+fl("prodi"))
 roles=[r for r in (g("roles") or []) if r]
 rh='<ul class="tags">'+J(f"<li>{e(r)}</li>" for r in roles)+"</ul>" if roles else ""
 df=fl("divisi")
 if not rh and not df:df="<p>Belum disebutkan.</p>"
 divisi=_sec("divisi","Divisi",rh+df)
 biaya=_sec("biaya","Biaya",fl("biaya") or "<p>Belum tercantum; bukan berarti gratis.</p>")
 gr=J(f'<li><b>{e(x.get("topic"))} · Hal. {e(x.get("page"))}</b>{e(x.get("text"))}</li>' for x in (g("guideFacts") or []))
 prs=J(f'<li><b>{e(x.get("topic"))} · Poster</b>{e(x.get("text"))}</li>' for x in (g("posterFacts") or []))
 sf=(f'<ul class="facts">{gr}</ul>' if gr else "")+(f'<ul class="facts">{prs}</ul>' if prs else "")
 if not sf:sf="<p>Belum ada kutipan.</p>"+("<p>Lihat panduan.</p>" if g("guideUrl") else "<p>Panduan belum ada.</p>")
 sumber='<details class="sources" id="panduan"><summary>Periksa sumber</summary>'+f'<p class="auto">{e("Kutipan" if g("hermes") else "Ekstraksi otomatis")} · {e({"vision":"Transkripsi visual","text":"Teks PDF","ocr":"OCR"}.get(g("guideMethod"),"PDF"))}</p>{sf}'+"</details>"
 asli=_sec("asli","Pengumuman",f'<div class="original">{e(g("body"))}</div><div class="actions">{ext(g("sourceUrl"),"Sumber")}{J(ext(u,"Tautan "+str(n+1)) for n,u in enumerate(x for x in (g("links") or []) if x not in (g("guideUrl"),g("applyUrl"))))}{ext("https://wa.me/?text="+quote(base+href(i),safe=""),"Bagikan WhatsApp")}</div>')
 grp=groups.get(latest,[])
 hist=J(f'<a href="{e(href(v))}">{day(v.get("publishedAt"))} · {e(v.get("kindLabel"))}</a>' for v in grp if v.get("id")!=id_)
 history=f'<details class="history"><summary>Riwayat tim ({len(grp)})</summary>{hist}</details>' if hist else ""
 return head+ring+jadwal+syarat+berkas+prodi+divisi+biaya+sumber+asli+history+"</article>"

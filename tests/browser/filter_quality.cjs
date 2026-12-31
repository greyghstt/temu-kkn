const assert=require("node:assert/strict");
const pw=require((process.env.KKN_MODULES||process.env.HOME+"/projects/grey-portfolio-rust/tests/node_modules")+"/playwright");
(async()=>{
 const baseURL=process.argv[2];
 for(const engine of [pw.chromium,pw.firefox]){
  const firefoxPath=process.env.KKN_FIREFOX || (require("node:fs").existsSync(pw.firefox.executablePath()) ? undefined : process.env.HOME+"/.cache/ms-playwright/firefox-1538/firefox/firefox");
  const browser=await engine.launch(engine===pw.firefox && firefoxPath ? {executablePath:firefoxPath}: {});
  try {
   const p=await browser.newPage({baseURL,viewport:{width:1366,height:768}});
   const errors=[];p.on("pageerror",e=>errors.push(e.message));
   const {items}=await (await p.request.get("/data.json")).json();
   const load=async(q,state="all")=>{await p.goto("/?"+q+"&status="+state);await p.waitForSelector('[data-status="'+state+'"][aria-pressed="true"]');};
   const count=async()=>Number((await p.locator("#count").innerText()).match(/\d+/)?.[0]||0);
   await load("prodi=ELINS");
   const programCount=await count();
   assert(programCount>0 && programCount<items.length,"program must narrow data");
   const tabCounts=await p.locator("#statuses button[data-status]").evaluateAll(bs=>Object.fromEntries(bs.map(b=>[b.dataset.status,Number(b.querySelector("span").textContent)])));
   assert.equal(Object.entries(tabCounts).filter(([s])=>s!=="all").reduce((n,[,v])=>n+v,0),programCount);
   assert.equal(tabCounts.all,programCount);
   assert.equal(await p.locator("#list .elig-value").filter({hasText:/belum disebut|tidak diketahui|belum pasti|dikecualikan/i}).count(),0);
   const rankInfo=await p.evaluate(()=>({
     best:Math.min(...items.filter(i=>matches(i,{prodi:"ELINS"})).map(i=>programRank(i,resolveProgram("ELINS")))),
     seq:Array.from(document.querySelectorAll("#list .entry")).map(e=>programRank(items.find(i=>i.id===e.dataset.row),resolveProgram("ELINS"))),
   }));
   assert.equal(rankInfo.seq[0],rankInfo.best,"default prodi filter starts with the best programme match");
   assert(rankInfo.seq.every((v,n)=>!n||rankInfo.seq[n-1]<=v),"programme-specific matches sort before cluster and open-to-all");
   await p.selectOption("#sort","deadline");
   await p.waitForFunction(()=>location.search.includes("sort=deadline"));
   await p.selectOption("#sort","");
   await p.waitForFunction(()=>!location.search.includes("sort="));
   await load("prodi=ELINS&faculty=Farmasi");
   assert.equal(await count(),0,"incompatible programme/faculty");
   await load("prodi=ELINS&degree=D4");
   assert.equal(await count(),0,"incompatible programme/degree");
   await load("prodi=ELINS&eligibility=unspecified");
   assert((await p.locator("#list .elig-value").allTextContents()).every(s=>s.includes("belum disebut")));
   await load("province="+encodeURIComponent("Belum terpetakan"));
   assert.equal(await count(),items.filter(i=>!i.province).length);
   await load("prodi=ELINS");
   await p.locator("#list .team").first().waitFor();
   await p.locator("#list .save").first().click();
   const nonElins=await p.evaluate(()=>items.find(i=>!matches(i,{prodi:"ELINS"})));
   assert(nonElins,"dataset needs a non-ELINS team for saved-filter coverage");
   await p.goto("/oprec/"+nonElins.id+"/");await p.locator(".save").click();
   await p.goto("/tersimpan/");await p.locator("#list .team").first().waitFor();
   assert.equal(await count(),2,"saved page should list both saved teams");
   await p.fill("#prodi","ELINS");
   await p.waitForFunction(()=>document.querySelector("#count").textContent.trim()==="1 hasil");
   assert.equal(await p.locator("#list .elig-value").filter({hasText:/belum disebut|tidak diketahui|belum pasti|dikecualikan/i}).count(),0);
   const unmapped=items.filter(i=>!i.province).length;
   if(unmapped){
    await p.goto("/statistik/");await p.locator("#ranking").waitFor();
    const row=p.locator('#ranking button[data-name="Belum terpetakan"]');
    assert.equal(Number(await row.locator("b").innerText()),unmapped);
    await row.click();
    await p.waitForFunction(()=>document.querySelector("#atlasResults").href.includes("province=Belum"));
    assert((await p.locator("#atlasResults").innerText()).includes(unmapped+" tim"));
   }
   const sikka=items.find(i=>i.title==="Sikka Bersua");
   if(sikka){
    assert.notEqual(sikka.status,"unknown");assert.equal(sikka.province,"Nusa Tenggara Timur");
    await p.goto("/oprec/"+sikka.id+"/");await p.locator("#profile-title").waitFor();
    const detail=await p.locator("body").innerText();
    assert(detail.includes("Kontak langsung"),"Sikka Bersua latest announcement is direct contact");
    assert(!detail.includes("Cek jadwal"),"Sikka Bersua must not show Cek jadwal");
   }
   for(const width of [320,390,1366]){
    await p.setViewportSize({width,height:844});await load("prodi=ELINS");
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
    await p.click("#toggle");assert(await p.getByRole("dialog").isVisible());await p.keyboard.press("Escape");
   }
   assert.deepEqual(errors,[]);
   console.log(engine.name(),"ELINS",programCount,"of",items.length,"unmapped",items.filter(i=>!i.province).length,"filter counts and mobile passed");
  }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1});

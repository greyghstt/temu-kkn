const assert = require("node:assert/strict");
const pw = require((process.env.KKN_MODULES || process.env.HOME + "/projects/grey-portfolio-rust/tests/node_modules") + "/playwright");
const baseURL=process.argv[2];
(async()=>{
 for(const engine of [pw.chromium,pw.firefox]){
  const firefoxPath=process.env.KKN_FIREFOX || (require("node:fs").existsSync(pw.firefox.executablePath()) ? undefined : process.env.HOME+"/.cache/ms-playwright/firefox-1538/firefox/firefox");
  const browser=await engine.launch(engine===pw.firefox && firefoxPath ? {executablePath:firefoxPath}: {});
  try {
   const c=await browser.newContext({baseURL,viewport:{width:1366,height:768}});
   const p=await c.newPage(); p.setDefaultTimeout(10000);
   const errors=[], downloads=[]; p.on("pageerror",e=>errors.push(e.message));p.on("download",d=>downloads.push(d.suggestedFilename()));
   const data=await (await p.request.get("/data.json")).json();
   await p.goto("/?status=all");await p.waitForSelector("[data-status=all][aria-pressed=true]");
   assert.equal(await p.locator("#programs option").count(),93);
   const before=await p.locator("#count").innerText();
   await p.click("#toggle"); await p.selectOption("#faculty","Teknik");await p.keyboard.press("Escape");
   assert.equal(await p.locator("#faculty").inputValue(),"");assert.equal(await p.locator("#count").innerText(),before);
   await p.click("#toggle");await p.selectOption("#faculty","Teknik");await p.click("#done");
   await p.waitForFunction(()=>document.querySelector("#chips").textContent.includes("Teknik"));
   await p.click("#chips .reset");
   await p.fill("#prodi","ELINS"); await p.selectOption("#sort","relevance");
   await p.waitForFunction(()=>document.querySelector("#chips").textContent.includes("ELINS"));
   assert((await p.locator("#count").innerText()).includes("hasil"));
   await p.click("#chips .reset");
   await p.locator("#list .save").first().click();await p.locator("#list .save").nth(1).click();
   await p.goto("/tersimpan/");await p.waitForSelector(".saved-more");
   assert.equal(await p.locator(".saved-more").count(),2);
   await p.locator(".saved-more summary").first().click();
   await p.locator(".saved-more textarea").first().fill("Catatan uji lokal");
   await p.locator(".saved-more input[type=checkbox]").first().check();
   await p.reload();await p.locator(".saved-more summary").first().click();
   assert.equal(await p.locator(".saved-more textarea").first().inputValue(),"Catatan uji lokal");
   assert(await p.locator(".saved-more input[type=checkbox]").first().isChecked());
   for(const cb of await p.locator(".saved-card-tools [data-compare]").all()) await cb.check();
   assert(await p.locator("#compare").innerText().then(s=>s.includes("Banding")));
   await p.goto("/tenggat/");await p.waitForSelector("#agendaList");
   const event=p.locator(".eventDetail:visible").first();
   if(await event.count()){await event.click();assert(await p.locator("dialog.eventDialog").isVisible());const eventRoute=await p.getByRole("link",{name:"Buka halaman acara"}).getAttribute("href");assert((await p.request.get(eventRoute)).ok());await p.keyboard.press("Escape");}
   const cal=p.locator("button.ics:visible").first();
   if(await cal.count()){await cal.click();assert(await p.locator("#calendar-choice").isVisible());assert.equal(downloads.length,0);await p.keyboard.press("Escape");}
   await p.click("#nextMonth");await p.click("#prevMonth");
   await p.goto("/statistik/");await p.waitForSelector("#map svg");
   assert(await p.locator("#ranking").innerText().then(s=>s.length>0));
   const alias=Object.keys(data.aliases)[0];
   if(alias){await p.goto("/oprec/"+alias+"/");const item=data.items.find(x=>x.id===data.aliases[alias]);if(item)assert.equal(await p.locator("h1").innerText(),item.title);}
   for(const width of [1366,390,320]){
    await p.setViewportSize({width,height:width===1366?768:844});
    for(const route of ["/","/statistik/","/tenggat/","/tersimpan/","/oprec/"+data.items[0].id+"/"]){
      await p.goto(route);await p.evaluate(()=>document.fonts.ready);
      assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),engine.name()+" overflow "+width+" "+route);
    }
   }
   assert.deepEqual(errors,[]);assert.deepEqual(downloads,[]);
   console.log(engine.name()+": filters, saved state, agenda, atlas, aliases, responsive OK");
  }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1});

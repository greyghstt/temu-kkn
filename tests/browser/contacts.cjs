const assert=require("node:assert/strict");
const pw=require((process.env.KKN_MODULES||process.env.HOME+"/projects/grey-portfolio-rust/tests/node_modules")+"/playwright");
(async()=>{
 const baseURL=process.argv[2];
 for(const engine of [pw.chromium,pw.firefox]){
  const firefoxPath=process.env.KKN_FIREFOX || (require("node:fs").existsSync(pw.firefox.executablePath()) ? undefined : process.env.HOME+"/.cache/ms-playwright/firefox-1538/firefox/firefox");
  const browser=await engine.launch(engine===pw.firefox && firefoxPath ? {executablePath:firefoxPath}: {});
  try {
   const context=await browser.newContext({baseURL,viewport:{width:1366,height:768}});
   await context.route("https://wa.me/**",route=>route.fulfill({status:200,contentType:"text/html",body:"<!doctype html><title>WhatsApp</title>"}));
   const p=await context.newPage();
   const errors=[];p.on("pageerror",e=>errors.push(e.message));
   const {items}=await (await p.request.get("/data.json")).json();
   const teams=items.filter(i=>Array.isArray(i.contacts)&&i.contacts.length);
   const without=items.filter(i=>!Array.isArray(i.contacts)||!i.contacts.length);
   assert(teams.length>0,"dataset needs teams with narahubung");
   assert(without.length>0,"dataset needs a team without narahubung");
   const multi=teams.find(i=>i.contacts.length>=2)||teams[0];
   const generic=teams.find(i=>i.contacts.some(c=>!c.name));
   await p.goto("/oprec/"+multi.id+"/");
   await p.locator("#profile-title").waitFor();
   assert(await p.locator("#kontak").isVisible(),"Narahubung section visible");
   assert(await p.locator('.switch a[href="#kontak"]').isVisible(),"Narahubung switch link visible");
   const cards=p.locator("#kontak .contact-card");
   assert.equal(await cards.count(),multi.contacts.length);
   const visible=await p.locator("#kontak").innerText();
   for(const c of multi.contacts){
    assert(!visible.includes(c.wa)&&!visible.includes("0"+c.wa.slice(2)),"phone digits stay out of visible CP text");
   }
   const links=p.locator("#kontak .contact-wa");
   assert.equal(await links.count(),multi.contacts.length);
   const aria=await links.evaluateAll(as=>as.map(a=>a.getAttribute("aria-label")));
   assert.equal(new Set(aria).size,aria.length,"accessible labels are unique");
   for(let idx=0;idx<multi.contacts.length;idx++){
    const c=multi.contacts[idx], a=links.nth(idx);
    assert.equal(await a.getAttribute("href"),"https://wa.me/"+c.wa);
    assert.equal(await a.getAttribute("target"),"_blank");
    const rel=(await a.getAttribute("rel"))||"";
    for(const token of ["noopener","noreferrer","nofollow"]) assert(rel.includes(token));
    assert((await a.innerText()).includes("Chat via WhatsApp"));
    const label=aria[idx];
    assert(label.includes("via WhatsApp"));
    if(c.name) assert(label.includes(c.name));
    const card=cards.nth(idx);
    if(c.name) assert((await card.locator(".contact-who").innerText()).includes(c.name));
    else assert((await card.locator(".contact-who").innerText()).match(/Narahubung/));
    if(c.role) assert((await card.locator(".contact-role").innerText()).trim()===c.role);
   }
   const original=await p.locator("#asli .original").innerText();
   assert(!original.includes(multi.contacts[0].wa),"raw announcement text stays redacted");
   const [popup]=await Promise.all([context.waitForEvent("page"),links.first().click()]);
   await popup.waitForLoadState();
   assert.equal(popup.url(),"https://wa.me/"+multi.contacts[0].wa,"WA button opens direct chat link");
   await popup.close();
   if(generic){
    await p.goto("/oprec/"+generic.id+"/");await p.locator("#profile-title").waitFor();
    const text=await p.locator("#kontak").innerText();
    assert(text.includes("Narahubung"),"generic contact has a label");
    assert((await p.locator('#kontak a[href^="https://wa.me/"]').count())>0);
   }
   const none=without[0];
   await p.goto("/oprec/"+none.id+"/");await p.locator("#profile-title").waitFor();
   assert.equal(await p.locator("#kontak").count(),0,"no CP section without contact");
   assert.equal(await p.locator('.switch a[href="#kontak"]').count(),0);
   assert.equal(await p.locator('a[href^="https://wa.me/"]').count(),0);
   for(const width of [320,390,1366]){
    await p.setViewportSize({width,height:844});
    await p.goto("/oprec/"+multi.id+"/");await p.locator("#profile-title").waitFor();
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"no horizontal overflow at "+width);
    const box=await p.locator("#kontak .contact-wa").first().boundingBox();
    assert(box && box.height>=44,"touch target height at "+width);
   }
   assert.deepEqual(errors,[]);
   console.log(engine.name(),"contacts",teams.length,"teams /",teams.reduce((n,i)=>n+i.contacts.length,0),"buttons, multi/generic/none and mobile passed");
   await context.close();
  }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1});

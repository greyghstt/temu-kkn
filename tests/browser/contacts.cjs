const assert=require("node:assert/strict");
const pw=require((process.env.KKN_MODULES||process.env.HOME+"/projects/grey-portfolio-rust/tests/node_modules")+"/playwright");
function contactLabel(contacts,index){
 const genericTotal=contacts.filter(c=>!c.role).length;
 let genericIndex=0;
 for(let i=0;i<contacts.length;i++){
  if(contacts[i].role){
   if(i===index) return contacts[i].role;
  }else{
   genericIndex++;
   if(i===index) return genericTotal===1?"Tim":"Tim "+genericIndex;
  }
 }
 throw new Error("contact index missing");
}
(async()=>{
 const baseURL=process.argv[2];
 for(const engine of [pw.chromium,pw.firefox]){
  const firefoxPath=process.env.KKN_FIREFOX || (require("node:fs").existsSync(pw.firefox.executablePath()) ? undefined : process.env.HOME+"/.cache/ms-playwright/firefox-1538/firefox/firefox");
  const browser=await engine.launch(engine===pw.firefox && firefoxPath?{executablePath:firefoxPath}:{});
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
   for(const item of teams){
    assert(Array.isArray(item.contacts)&&item.contacts.length<=6,"contact limit");
    for(const c of item.contacts){
     assert.deepEqual(Object.keys(c).sort(),["role","wa"],"public contact has only role and wa");
     assert(!Object.hasOwn(c,"name"),"public contact must not carry a name");
    }
   }
   const multi=teams.find(i=>i.contacts.length>=2&&i.contacts.some(c=>c.role))||teams[0];
   const generic=teams.find(i=>i.contacts.every(c=>!c.role))||teams.find(i=>i.contacts.some(c=>!c.role));
   await p.goto("/oprec/"+multi.id+"/");
   await p.locator("#profile-title").waitFor();
   assert(await p.locator(".actions .cp-group").isVisible(),"CP group is visible in action row");
   assert(await p.locator(".actions .cp-group .cp-label").isVisible(),"CP label is visible");
   assert.equal((await p.locator(".actions .cp-label").innerText()).trim(),"CP");
   assert.equal(await p.locator("#kontak").count(),0,"no separate Narahubung section");
   assert.equal(await p.locator('section#kontak').count(),0);
   assert.equal(await p.locator('a[href="#kontak"]').count(),0);
   const links=p.locator(".actions .cp-group .cp-button");
   assert.equal(await links.count(),multi.contacts.length);
   assert.equal(await p.locator('a[href^="https://wa.me/"]').count(),multi.contacts.length,"only CP buttons link to WhatsApp");
   assert(await p.locator(".actions .action-divider").isVisible(),"divider separates CP group");
   {
    const actionsBox=await p.locator(".actions").boundingBox();
    const cpBox=await p.locator(".actions .cp-group").boundingBox();
    assert(actionsBox&&cpBox,"action and CP boxes available");
    assert(Math.abs((actionsBox.x+actionsBox.width)-(cpBox.x+cpBox.width))<=2,"CP group is flush right in action row");
   }
   const visible=await p.locator(".actions").innerText();
   for(const c of multi.contacts){
    assert(!visible.includes(c.wa)&&!visible.includes("0"+c.wa.slice(2)),"phone digits stay out of visible CP text");
   }
   const aria=await links.evaluateAll(as=>as.map(a=>a.getAttribute("aria-label")));
   assert.equal(new Set(aria).size,aria.length,"accessible labels are unique");
   for(let idx=0;idx<multi.contacts.length;idx++){
    const c=multi.contacts[idx],a=links.nth(idx),label=contactLabel(multi.contacts,idx);
    assert.equal(await a.getAttribute("href"),"https://wa.me/"+c.wa);
    assert.equal(await a.getAttribute("target"),"_blank");
    const rel=(await a.getAttribute("rel"))||"";
    for(const token of ["noopener","noreferrer","nofollow"]) assert(rel.includes(token));
    assert.equal((await a.locator("span").innerText()).trim(),label,"button label uses cluster or Tim, no name");
    assert.equal(aria[idx],"Chat CP "+label+" via WhatsApp");
   }
   const original=await p.locator("#asli .original").innerText();
   assert(!original.includes(multi.contacts[0].wa),"raw announcement text stays redacted");
   const [popup]=await Promise.all([context.waitForEvent("page"),links.first().click()]);
   await popup.waitForLoadState();
   assert.equal(popup.url(),"https://wa.me/"+multi.contacts[0].wa,"WA button opens direct chat link");
   await popup.close();
   if(generic){
    await p.goto("/oprec/"+generic.id+"/");await p.locator("#profile-title").waitFor();
    const genericLinks=p.locator(".actions .cp-group .cp-button");
    assert.equal(await genericLinks.count(),generic.contacts.length);
    for(let idx=0;idx<generic.contacts.length;idx++){
     const label=contactLabel(generic.contacts,idx);
     assert(label==="Tim"||/^Tim \d+$/.test(label),"generic contact uses Tim label");
     assert.equal((await genericLinks.nth(idx).locator("span").innerText()).trim(),label);
    }
    assert((await p.locator(".actions .cp-group").innerText()).includes("CP"));
   }
   const none=without[0];
   await p.goto("/oprec/"+none.id+"/");await p.locator("#profile-title").waitFor();
   assert.equal(await p.locator(".cp-group").count(),0,"no CP group without contact");
   assert.equal(await p.locator(".action-divider").count(),0,"no divider without contact");
   assert.equal(await p.locator('a[href^="https://wa.me/"]').count(),0);
   for(const width of [320,390,1366]){
    await p.setViewportSize({width,height:844});
    await p.goto("/oprec/"+multi.id+"/");await p.locator("#profile-title").waitFor();
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"no horizontal overflow at "+width);
    for(let idx=0;idx<multi.contacts.length;idx++){
     const box=await links.nth(idx).boundingBox();
     assert(box&&box.height>=44,"touch target height at "+width);
     assert(box.x>=0&&box.x+box.width<=width+1,"button stays inside viewport at "+width);
    }
    const div=await p.locator(".action-divider").boundingBox();
    assert(div,"divider visible at "+width);
    if(width<=390) assert(div.width>div.height,"horizontal divider on mobile");
    else assert(div.height>div.width,"vertical divider on desktop");
   }
   assert.deepEqual(errors,[]);
   console.log(engine.name(),"contacts",teams.length,"teams /",teams.reduce((n,i)=>n+i.contacts.length,0),"buttons, CP action-row, clusters, divider, generic/none and mobile passed");
   await context.close();
  }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1});

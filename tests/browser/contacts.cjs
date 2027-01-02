const assert=require("node:assert/strict");
const pw=require((process.env.KKN_MODULES||process.env.HOME+"/projects/grey-portfolio-rust/tests/node_modules")+"/playwright");
function expectation(contacts){
 const total=contacts.length;
 const roles=contacts.map(c=>c.role);
 const clusterLayout=total>1&&roles.every(Boolean);
 const hasCluster=roles.some(Boolean);
 let layout,caption;
 if(total===1){layout="single";caption="1 CP";}
 else if(clusterLayout){layout="cluster";caption=total+" CP per klaster";}
 else if(!hasCluster){layout="generic";caption=total+" CP";}
 else{layout="mixed";caption=total+" CP";}
 const roleCounts={},seen={};
 for(const role of roles) if(role) roleCounts[role]=(roleCounts[role]||0)+1;
 const genericTotal=roles.filter(r=>!r).length;
 let genericIndex=0;
 const pairs=[];
 for(const role of roles){
  if(role){
   seen[role]=(seen[role]||0)+1;
   const label=roleCounts[role]>1?role+" "+seen[role]:role;
   pairs.push({label,aria:"Chat CP "+label+" via WhatsApp"});
  }else if(total===1){
   pairs.push({label:"Chat",aria:"Chat CP via WhatsApp"});
  }else{
   genericIndex++;
   if(hasCluster){
    const label=genericTotal===1?"Tim":"Tim "+genericIndex;
    pairs.push({label,aria:"Chat CP "+label+" via WhatsApp"});
   }else{
    pairs.push({label:"CP "+genericIndex,aria:"Chat CP "+genericIndex+" via WhatsApp"});
   }
  }
 }
 return {layout,caption,pairs};
}
async function checkTeam(p,team){
 const exp=expectation(team.contacts);
 await p.goto("/oprec/"+team.id+"/");
 await p.locator("#profile-title").waitFor();
 const group=p.locator(".actions .cp-group");
 assert(await group.isVisible(),"CP group visible in action row");
 assert.equal(await group.getAttribute("data-cp-layout"),exp.layout,"CP layout "+(team.title||team.id));
 assert.equal((await group.locator(".cp-label").innerText()).trim(),exp.caption,"CP caption "+(team.title||team.id));
 const links=group.locator(".cp-button");
 assert.equal(await links.count(),exp.pairs.length,"button count "+(team.title||team.id));
 assert.equal(await p.locator('a[href^="https://wa.me/"]').count(),exp.pairs.length,"WA links only in CP buttons");
 assert.equal(await p.locator("#kontak").count(),0,"no separate Narahubung section");
 assert.equal(await p.locator('a[href="#kontak"]').count(),0);
 const visible=await p.locator(".actions").innerText();
 for(const c of team.contacts){
  assert(!visible.includes(c.wa)&&!visible.includes("0"+c.wa.slice(2)),"phone digits stay out of visible CP text");
 }
 const aria=await links.evaluateAll(as=>as.map(a=>a.getAttribute("aria-label")));
 assert.equal(new Set(aria).size,aria.length,"accessible labels are unique");
 for(let idx=0;idx<team.contacts.length;idx++){
  const c=team.contacts[idx],a=links.nth(idx),pair=exp.pairs[idx];
  assert.equal(await a.getAttribute("href"),"https://wa.me/"+c.wa);
  assert.equal(await a.getAttribute("target"),"_blank");
  const rel=(await a.getAttribute("rel"))||"";
  for(const token of ["noopener","noreferrer","nofollow"]) assert(rel.includes(token));
  assert.equal((await a.locator("span").innerText()).trim(),pair.label,"visible label "+(team.title||team.id));
  assert.equal(aria[idx],pair.aria,"aria label "+(team.title||team.id));
 }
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
   const single=teams.find(i=>i.contacts.length===1);
   const genericPair=teams.find(i=>i.contacts.length===2&&i.contacts.every(c=>!c.role));
   const clusterPair=teams.find(i=>i.contacts.length===2&&i.contacts.every(c=>c.role))
     ||teams.find(i=>i.contacts.length>=2&&i.contacts.every(c=>c.role));
   const clusterThree=teams.find(i=>i.contacts.length>=3&&i.contacts.every(c=>c.role));
   const mixed=teams.find(i=>i.contacts.some(c=>c.role)&&i.contacts.some(c=>!c.role));
   assert(single&&genericPair&&clusterPair,"dataset needs single, generic-pair and cluster CP cases");
   const tested=[];
   for(const [name,team] of [["single",single],["generic2",genericPair],["cluster2",clusterPair],["cluster3",clusterThree],["mixed",mixed]]){
    if(!team) continue;
    await checkTeam(p,team);
    tested.push(name);
   }
   const main=clusterPair;
   await p.goto("/oprec/"+main.id+"/");await p.locator("#profile-title").waitFor();
   assert(await p.locator(".actions .action-divider").isVisible(),"divider separates CP group");
   const actionsBox=await p.locator(".actions").boundingBox();
   const cpBox=await p.locator(".actions .cp-group").boundingBox();
   const buttonsBox=await p.locator(".actions .action-buttons").boundingBox();
   const dividerBox=await p.locator(".actions .action-divider").boundingBox();
   assert(actionsBox&&cpBox&&buttonsBox&&dividerBox,"action, buttons, divider and CP boxes available");
   assert(Math.abs((actionsBox.x+actionsBox.width)-(cpBox.x+cpBox.width))<=2,"CP group is flush right in action row");
   assert(await p.locator(".actions").evaluate(el=>el.classList.contains("is-cp-row")),"CP shares action row on desktop");
   {
    const leftGap=dividerBox.x-(buttonsBox.x+buttonsBox.width);
    const rightGap=cpBox.x-(dividerBox.x+dividerBox.width);
    assert(Math.abs(leftGap-rightGap)<=2,"divider is centered between action buttons and CP group");
   }
   const original=await p.locator("#asli .original").innerText();
   assert(!original.includes(main.contacts[0].wa),"raw announcement text stays redacted");
   const links=p.locator(".actions .cp-group .cp-button");
   const [popup]=await Promise.all([context.waitForEvent("page"),links.first().click()]);
   await popup.waitForLoadState();
   assert.equal(popup.url(),"https://wa.me/"+main.contacts[0].wa,"WA button opens direct chat link");
   await popup.close();
   const none=without[0];
   await p.goto("/oprec/"+none.id+"/");await p.locator("#profile-title").waitFor();
   assert.equal(await p.locator(".cp-group").count(),0,"no CP group without contact");
   assert.equal(await p.locator(".action-divider").count(),0,"no divider without contact");
   assert.equal(await p.locator('a[href^="https://wa.me/"]').count(),0);
   for(const width of [320,390,768,1366]){
    await p.setViewportSize({width,height:844});
    await p.goto("/oprec/"+main.id+"/");await p.locator("#profile-title").waitFor();
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"no horizontal overflow at "+width);
    if(width===768){
     const buttonsBox=await p.locator(".actions .action-buttons").boundingBox();
     const wrapBox=await p.locator(".actions .cp-wrap").boundingBox();
     const dividerBox=await p.locator(".actions .action-divider").boundingBox();
     const cpBox=await p.locator(".actions .cp-group").boundingBox();
     const sameRow=await p.locator(".actions").evaluate(el=>el.classList.contains("is-cp-row"));
     if(sameRow){
      const leftGap=dividerBox.x-(buttonsBox.x+buttonsBox.width);
      const rightGap=cpBox.x-(dividerBox.x+dividerBox.width);
      assert(Math.abs(leftGap-rightGap)<=2,"tablet same-row divider stays centered");
     }else{
      assert(wrapBox.y>=buttonsBox.y+buttonsBox.height-1,"wrapped tablet CP sits on the next row");
     }
    }
    const boxes=await p.locator(".actions .cp-group .cp-button").evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height};}));
    assert.equal(boxes.length,main.contacts.length);
    for(const box of boxes){
     assert(box.height>=44,"touch target height at "+width);
     assert(box.x>=0&&box.x+box.width<=width+1,"button stays inside viewport at "+width);
    }
    const actions=await p.locator(".actions").boundingBox();
    const cp=await p.locator(".actions .cp-group").boundingBox();
    assert(Math.abs((actions.x+actions.width)-(cp.x+cp.width))<=2,"CP group flush right at "+width);
    const div=await p.locator(".action-divider").boundingBox();
    assert(div,"divider visible at "+width);
    if(width<=390) assert(div.width>div.height,"horizontal divider on mobile");
    else assert(div.height>div.width,"vertical divider on desktop");
   }
   assert.deepEqual(errors,[]);
   console.log(engine.name(),"contacts",teams.length,"teams /",teams.reduce((n,i)=>n+i.contacts.length,0),"buttons, layouts ["+tested.join(", ")+"], labels, divider, generic/none and mobile passed");
   await context.close();
  }finally{await browser.close();}
 }
})().catch(e=>{console.error(e);process.exitCode=1});

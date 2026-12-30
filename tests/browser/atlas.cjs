const mods=process.env.KKN_MODULES||process.env.HOME+"/projects/grey-portfolio-rust/tests/node_modules";
const {chromium}=require(mods+"/playwright"), assert=require("node:assert/strict");
const baseURL=process.argv[2];
(async()=>{
 const [data,history]=await Promise.all([fetch(baseURL+"/data.json").then(r=>r.json()),fetch(baseURL+"/history.json").then(r=>r.json())]);
 const items=data.items;assert.equal(history.length,items.reduce((n,i)=>n+i.repeatCount,0));
 let browser=await chromium.launch();
 try {
 for (const width of [320,390,1366]) {
  const context=await browser.newContext({baseURL,viewport:{width,height:width===1366?768:844}});
  const p=await context.newPage();let errors=[];p.on("pageerror",e=>errors.push(e.message));
  await p.goto("/statistik/");await p.waitForSelector("#map svg");
  const metrics=async()=>p.locator("#metrics strong").evaluateAll(x=>x.map(n=>Number(n.textContent)));
  const check=async rows=>assert.deepEqual(await metrics(),[rows.length,rows.filter(i=>i.status==="open").length,new Set(rows.map(i=>i.province).filter(Boolean)).size]);
  await check(items);
  assert.deepEqual(await p.locator("#metrics small").allTextContents(),["Jumlah tim","Rekrutmen dibuka","Jumlah provinsi"]);
  assert.equal(await p.locator("#metrics").evaluate(el=>getComputedStyle(el).gridTemplateColumns.trim().split(/\s+/).length),3);
  assert.equal(await p.locator("#breakdown, .atlasStateGrid, .atlasMeter").count(),0);
  for(const label of ["Status rekrutmen","Klaster yang dibutuhkan","Prodi yang diutamakan","Divisi yang dibutuhkan"])
    assert.equal(await p.getByRole("heading",{name:label,exact:true}).count(),0);
  await p.locator("#statuses [data-status='contact']").click();await check(items.filter(i=>i.status==="contact"));
  await p.locator("#statuses [data-status='all']").click();await check(items);
  const expected=items.filter(i=>i.status==="open"&&i.deadline).sort((a,b)=>a.deadline.localeCompare(b.deadline)||a.title.localeCompare(b.title,"id")).slice(0,5);
  assert.deepEqual(await p.locator(".atlas-deadlines time").evaluateAll(x=>x.map(n=>n.dateTime)),expected.map(i=>i.deadline));
  assert(!(await p.locator("#content").innerText()).includes("Tenggat diketahui"));
  assert.equal(await p.locator("#periodOverview .periodBlock").count(),4);
  const top=items.find(i=>i.province)?.province;
  if(top){await p.locator("#province").selectOption(top);await check(items.filter(i=>i.province===top));await p.click("#clearMap");await check(items);}
  const period=items.find(i=>i.period)?.period;
  if(period){await p.locator("#periodOverview [data-period='"+period+"']").click();await check(items.filter(i=>i.period===period));await p.locator("#periodOverview [data-period='"+period+"']").click();await check(items);}
  await p.locator("#statuses [data-status='unknown']").click();await check(items.filter(i=>i.status==="unknown"));
  await p.locator("#statuses [data-status='all']").click();await check(items);
  assert(!(await p.locator("#history").isVisible()));
  await p.locator(".atlasArchive summary").click();
  assert.equal(await p.locator("#archive .record").count(),Math.min(items.length,25));
  await p.fill("#find","NORESULT999XYZ");assert.equal(await p.locator("#archive .record").count(),0);
  await p.fill("#find","");await p.check("#reposts");assert.equal(await p.locator("#archive .record").count(),Math.min(history.length,25));
  await p.locator(".atlasArchive summary").click();
  await p.locator("#official summary").click();assert(await p.locator("#official .officialContext").isVisible());
  await p.locator("#official summary").click();
  assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"overflow "+width);
  assert.deepEqual(errors,[]);
  console.log("atlas data, filters, map, archive, responsive OK",width);
  await context.close();
 }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1})

const {chromium}=require((process.env.KKN_MODULES||process.env.HOME+"/projects/grey-portfolio-rust/tests/node_modules")+"/playwright");
const assert=require("node:assert/strict");
(async()=>{
 const baseURL=process.argv[2], browser=await chromium.launch();
 const data=await fetch(baseURL+"/data.json").then(r=>r.json());
 try{
 for(const width of [320,390,1366]){
   const c=await browser.newContext({baseURL,viewport:{width,height:768}});
   const p=await c.newPage(), errors=[];p.on("pageerror",e=>errors.push(e.message));
   for(const state of ["contact","info","future","closed","unknown"]){
     await p.goto("/?status="+state);await p.waitForSelector('#statuses button[data-status="'+state+'"][aria-pressed=true]');
     const ids=await p.locator("#list a[href*='/oprec/']").evaluateAll(a=>[...new Set(a.map(x=>x.pathname.split("/")[2]))]);
     assert(ids.every(id=>data.items.some(i=>i.id===id&&i.status===state)),state+" wrong cards");
     if(data.items.some(i=>i.status===state)) assert(ids.length>0,state+" empty");
     assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),width+" overflow");
   }
   await p.goto("/?status=contact"); await p.waitForSelector('#statuses button[data-status="contact"][aria-pressed=true]');
   assert.equal(await p.locator('#statuses button[data-status="info"]').isVisible(),data.items.some(i=>i.status==="info"));
   await p.goto("/?status=info"); await p.waitForSelector('#statuses button[data-status="info"][aria-pressed=true]');
   assert.deepEqual(errors,[]); await c.close();
   console.log("OK recruitment tabs "+width);
 }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});

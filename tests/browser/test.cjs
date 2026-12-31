// Accessibility and reflow across current pages. Interactions are covered by
// next.cjs, controls.cjs, atlas.cjs and recruitment.cjs.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const mods = process.env.KKN_MODULES || process.env.HOME + "/projects/grey-portfolio-rust/tests/node_modules";
const pw = require(mods + "/playwright");
const Axe = require(mods + "/@axe-core/playwright").default;
const baseURL = process.argv[2];

(async () => {
  for (const width of [1440,390,320,900,768]) {
    const engine = width===900 ? pw.firefox : pw.chromium;
    const firefoxPath = process.env.KKN_FIREFOX || (fs.existsSync(pw.firefox.executablePath()) ? undefined : process.env.HOME+"/.cache/ms-playwright/firefox-1538/firefox/firefox");
    const browser = await engine.launch(engine===pw.firefox && firefoxPath ? {executablePath:firefoxPath} : {});
    try {
      const c = await browser.newContext({baseURL,viewport:{width,height:900}});
      const p = await c.newPage(), errors = [];
      p.on("pageerror",e=>errors.push(e.message));
      p.on("console",m=>{if(m.type()==="error")errors.push(m.text().slice(0,100));});
      const data=await (await p.request.get("/data.json")).json();
      async function check(name) {
        await p.evaluate(()=>document.fonts.ready);
        assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),name+" overflow at "+width);
        if(process.env.SHOTS)await p.screenshot({path:process.env.SHOTS+"/"+name+width+".jpg"});
        if([1440,390].includes(width)&&!process.env.FAST){
          const result=await new Axe({page:p}).withTags(["wcag2a","wcag2aa","wcag21aa","wcag22aa"]).analyze();
          assert.deepEqual(result.violations.map(v=>[name,width,v.id,v.nodes.map(n=>n.target)]),[]);
        }
      }
      await p.goto("/?status=all");
      await p.locator('#statuses button[data-status="all"][aria-pressed="true"]').waitFor();
      await check("home");
      await p.click("#toggle");
      await p.locator("#filters[open]").waitFor();
      await check("filter");
      await p.keyboard.press("Escape");
      await p.locator("#list .save").first().click();
      await p.goto("/tersimpan/");await p.locator(".saved-more").first().waitFor();
      await check("saved");
      const rich=data.items.find(i=>i.hasGuide)||data.items[0];
      await p.goto("/oprec/"+rich.id+"/");await p.locator("h1").waitFor();
      await check("detail");
      await p.goto("/statistik/");await p.locator("#map svg").waitFor();
      await check("atlas");
      await p.locator(".atlasArchive > summary").click();
      await p.locator(".atlasRecord").first().waitFor();
      await check("archive");
      await p.goto("/tenggat/");await p.locator("#agendaList").waitFor();await check("agenda");
      await p.goto("/tentang/");await check("about");
      assert.deepEqual(errors,[]);
      console.log(engine.name(),width,"accessibility/reflow OK");
    } finally {await browser.close();}
  }
})().catch(e=>{console.error(e);process.exitCode=1;});

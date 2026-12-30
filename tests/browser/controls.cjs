const assert = require("node:assert/strict");
const fs = require("node:fs");
const mods = process.env.KKN_MODULES || process.env.HOME + "/projects/grey-portfolio-rust/tests/node_modules";
const pw = require(mods + "/playwright");
const Axe = require(mods + "/@axe-core/playwright").default;
const baseURL = process.argv[2];
(async () => {
  for (const engine of [pw.chromium, pw.firefox]) {
    const firefoxPath = process.env.KKN_FIREFOX || (fs.existsSync(pw.firefox.executablePath()) ? undefined : process.env.HOME + "/.cache/ms-playwright/firefox-1538/firefox/firefox");
    const browser = await engine.launch(engine === pw.firefox && firefoxPath ? {executablePath:firefoxPath} : {});
    try {
      const c = await browser.newContext({baseURL, viewport:{width:1366,height:768}});
      const p = await c.newPage(), problems = [];
      p.on("pageerror", err => problems.push(err.message));
      const data = await (await p.request.get("/data.json")).json();
      const verifyBounds = async () => {
        const bounds = await p.locator(".program-menu").boundingBox();
        assert(bounds && bounds.x >= 0 && bounds.x + bounds.width <= (await p.evaluate(()=>innerWidth))+1, "picker exceeds viewport");
        assert(await p.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1));
      };
      for (const width of [1366,390,320]) {
        await p.setViewportSize({width,height:width === 1366?768:844});
        await p.goto("/?status=all");
        await p.waitForSelector("[data-status=all][aria-pressed=true]");
        const prodi = p.getByRole("combobox",{name:"Program studi"});
        await prodi.click(); assert.equal(await p.locator(".program-option").count(),93);
        await verifyBounds();
        await prodi.fill("ELINS"); await p.waitForSelector(".program-option");
        assert.equal(await p.locator(".program-option").first().locator("strong").innerText(),"Elektronika dan Instrumentasi");
        await prodi.press("ArrowDown"); assert(await prodi.getAttribute("aria-activedescendant"));
        if(process.env.SHOTS) await p.screenshot({path:process.env.SHOTS + "/" + engine.name()+"-prodi-"+width+".png"});
        await prodi.press("Enter"); assert.equal(await prodi.inputValue(),"Elektronika dan Instrumentasi");
        assert.equal(await prodi.getAttribute("aria-expanded"),"false");
        await prodi.fill("tidak-ada-123"); assert.equal(await p.locator(".program-empty").innerText(),"Tidak ada pilihan yang cocok.");
        await prodi.press("Escape"); assert.equal(await prodi.inputValue(),"tidak-ada-123"); assert.equal(await prodi.getAttribute("aria-expanded"),"false");
        await prodi.fill(""); await p.locator(".program-option").first().click();
        assert(await prodi.inputValue()); assert.equal(await prodi.getAttribute("aria-expanded"),"false");
        await p.locator("#chips .reset").click();
        await p.click("#toggle");
        await p.selectOption("#faculty","Teknik"); await p.click("#done");
        await p.waitForFunction(()=>document.querySelector("#chips").textContent.includes("Teknik"));
        await p.locator("#chips .reset").click();
        // Native values remain usable by keyboard, with modern picker when supported.
        let sel=p.locator("#sort"); let first=await sel.inputValue();
        await sel.focus(); await sel.press("ArrowDown"); await sel.press("Enter"); await sel.press("Escape");
        if (await sel.inputValue()===first) await sel.selectOption("name");
        await sel.press("Escape");
        assert.notEqual(await sel.inputValue(),first);
        if(width===1366 && engine===pw.chromium && process.env.SHOTS) {
          await p.locator("#province").click();
          await p.screenshot({path:process.env.SHOTS + "/native-dropdown.png"});
          await p.keyboard.press("Escape");
        }
        if(width===390 && engine===pw.chromium) {
          await prodi.click(); await prodi.fill("ELINS");
          const result = await new Axe({page:p}).withTags(["wcag2a","wcag2aa","wcag21aa"]).analyze();
          assert.deepEqual(result.violations.map(v=>[v.id,v.nodes.map(n=>n.target)]),[]);
          await prodi.press("Escape");
        }
        await p.locator("#list .save").first().click();
        await p.goto("/tersimpan/"); await p.waitForSelector(".saved-more");
        await p.getByRole("combobox",{name:"Program studi"}).click(); await verifyBounds();
        await p.keyboard.press("Escape");
        const stage=p.locator("select.stage").first();
        await stage.selectOption("Diterima"); await p.reload(); await stage.waitFor(); assert.equal(await stage.inputValue(),"Diterima");
        // Clear isolated browser-local data so each viewport starts identically.
        await p.evaluate(()=>localStorage.clear());
        await p.goto("/statistik/"); await p.waitForSelector("#map svg");
        const province=data.items.find(x=>x.province)?.province;
        if(province) { await p.selectOption("#province",province); assert.equal(await p.locator("#province").inputValue(),province); await p.click("#clearMap"); assert.equal(await p.locator("#province").inputValue(),""); }
        await p.locator(".atlasArchive > summary").click(); await p.locator("#histKind").waitFor();
        await p.goto("/tenggat/"); await p.locator("#agendaType").waitFor();
        await p.selectOption("#agendaType","");
        assert(await p.evaluate(()=>document.documentElement.scrollWidth <= innerWidth+1));
        console.log(engine.name(),width,"controls, filters, keyboard, saved progress and layout OK");
      }
      assert.deepEqual(problems,[]);
      console.log(engine.name(),"customizable select support:",await p.evaluate(()=>CSS.supports("appearance: base-select") && CSS.supports("selector(select::picker(select))")));
    } finally { await browser.close(); }
  }
})().catch(e=>{console.error(e);process.exitCode=1});

const mods =
    process.env.KKN_MODULES ||
    require("node:path").resolve("node_modules"),
  pw = require(mods + "/playwright"),
  Axe = require(mods + "/@axe-core/playwright").default;
const assert = require("node:assert/strict"),
  baseURL = process.argv[2],
  errors = [];
(async () => {
  for (const width of [1440, 390, 320, 900, 768]) {
    const ff = width === 900;
    const browser = ff
      ? await pw.firefox.launch({
          executablePath:
            process.env.KKN_FIREFOX ||
            (require("node:fs").existsSync(pw.firefox.executablePath())
              ? undefined
              : process.env.HOME +
                "/.cache/ms-playwright/firefox-1538/firefox/firefox"),
        })
      : await pw.chromium.launch();
    try {
      const c = await browser.newContext({
          viewport: { width, height: 900 },
          baseURL,
        }),
        p = await c.newPage();
      p.setDefaultTimeout(9000);
      p.on("pageerror", (e) => errors.push(e.message));
      p.on("console", (m) => {
        if (m.type() === "error") errors.push(m.text().slice(0, 100));
      });
      const $ = (s) => p.locator(s).first();
      async function check(name) {
        await p.evaluate(() => document.fonts.ready);
        if (
          await p.evaluate(
            () => document.documentElement.scrollWidth > innerWidth,
          )
        )
          errors.push("overflow " + name + width);
        if (process.env.SHOTS)
          await p.screenshot({
            path: process.env.SHOTS + "/" + name + width + ".jpg",
          });
        if ([1440, 390].includes(width) && !process.env.FAST) {
          const result = await new Axe({ page: p })
            .withTags(["wcag2a", "wcag2aa", "wcag21aa", "wcag22aa"])
            .analyze();
          for (const v of result.violations)
            errors.push([
              name,
              width,
              v.id,
              v.nodes[0].target,
              v.nodes[0].failureSummary.slice(0, 160),
            ]);
        }
      }
      await p.goto("/");
      await $("[data-status]").waitFor();
      if (width > 820) {
        await $("#preview .explore").waitFor();
        await $(".team").click();
        await $("#preview .paper").waitFor();
      }
      await check("home");
      await $("#toggle").click();
      await check("filter");
      await $("#prodi").fill("ELINS");
      await $("#done").click();
      assert(p.url().includes("prodi=ELINS"));
      await $(".reset").click();
      await $("[data-status=all]").click();
      await $("#q").fill("XXNONE999");
      assert.equal(await $(".entry").count(), 0);
      await $("#q").fill("");
      await $("#more").click();
      assert.equal(await p.locator(".team").count(), 50);
      await $(".save").click();
      await p.locator(".entry .save").nth(1).click();
      await $("nav a:last-child").click();
      await $(".stage").waitFor();
      await $("summary").click();
      assert.equal(
        await p.locator("#compare table tr:first-child td").count(),
        2,
      );
      await check("saved");
      await $(".stage").selectOption("Diterima");
      await p.reload();
      await $(".stage").waitFor();
      assert.equal(await $(".stage").inputValue(), "Diterima");
      const url = await $(".team").getAttribute("href");
      await p.goto(url);
      await check("detail");
      await $("nav a:nth-child(2)").click();
      await $("#map svg").waitFor();
      await check("map");
      assert.equal(await p.locator("#map path").count(), 38);
      const total = Number(await $("#metrics strong").textContent());
      assert.equal(await p.locator(".atlasRecord").count(), total);
      await $("#reposts").check();
      assert.equal(
        await p.locator(".atlasRecord").count(),
        Number(await p.locator("#metrics strong").nth(1).textContent()),
      );
      await $("#find").fill("XXNONE888");
      assert.equal(await p.locator(".atlasRecord").count(), 0);
      await $("#find").fill("");
      await $("#reposts").uncheck();
      await $("#map circle")
        .first()
        .evaluate((e) => e.dispatchEvent(new MouseEvent("click")));
      assert(await $("#province").inputValue());
      await $("#clearMap").click();
      await $("#ranking button").click();
      assert(Number(await $("#metrics strong").textContent()) < total);
      await $("#clearMap").click();
      assert.equal(await p.locator(".atlasRecord").count(), total);
      await $("nav a:nth-child(3)").click();
      await check("agenda");
      await p.goto("/tentang/");
      await check("about");
      console.log("done", width, errors.length);
    } finally {
      await browser.close();
    }
  }
  console.log(JSON.stringify(errors.slice(0, 20)));
  assert.equal(errors.length, 0);
})().catch((e) => {
  console.error(e, errors.slice(0, 4));
  process.exit(1);
});

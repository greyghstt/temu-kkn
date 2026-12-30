const pw = require(
  (process.env.KKN_MODULES ||
    require("node:path").resolve("node_modules")) +
    "/playwright",
);
const assert = require("node:assert/strict");
(async () => {
  const browser = await pw.chromium.launch();
  try {
    const p = await browser.newPage({
      baseURL: process.argv[2],
      viewport: { width: 390, height: 844 },
    });
    p.setDefaultTimeout(6000);
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    await p.goto("/?status=all");
    await p.waitForSelector("[data-status=all][aria-pressed=true]");
    await p.click("#toggle");
    assert.equal(await p.locator("#programs option").count(), 93);
    await p.locator('input[name="eligibility"][value="unknown"]').check();
    await p.click("#done");
    await p.fill("#prodi", "ELINS");
    await p.waitForFunction(
      () => document.querySelector("#chips").textContent.includes("ELINS"),
    );
    await p.click("#chips .reset");
    for (let i = 0; i < 3; i++) await p.locator("#list .save").nth(i).click();
    await p.goto("/tersimpan/");
    await p.waitForSelector(".saved-more");
    assert.equal(await p.locator("#list .entry").count(), 3);
    await p.click("#compare summary");
    const cmp = p.locator("#compare input[data-compare]");
    assert.equal(await cmp.count(), 3);
    for (let i = 0; i < 3; i++) await cmp.nth(i).check();
    assert.equal(await p.locator("#compare table thead th").count(), 4);
    assert.equal(
      await p.locator("#compare table tbody tr:first-child td").count(),
      3,
    );
    await p.locator(".saved-more summary").first().click();
    await p.locator("textarea").first().fill("Catatan lokal uji");
    await p.locator(".saved-more input").first().check();
    await p.reload();
    await p.locator(".saved-more summary").first().click();
    assert.equal(
      await p.locator("textarea").first().inputValue(),
      "Catatan lokal uji",
    );
    assert(await p.locator(".saved-more input").first().isChecked());
    await p.locator(".entry .save").first().click();
    await p.locator(".saved-undo button").click();
    await p.waitForFunction(
      () => document.querySelectorAll(".entry").length === 3,
    );
    await p.goto("/tenggat/");
    await p.waitForSelector("#agendaList");
    const add = p.locator("button.ics:visible").first();
    if (await add.count()) {
      await add.click();
      const panel = p.locator("#calendar-choice");
      assert(await panel.isVisible());
      const link = new URL(
        await panel.locator("a").first().getAttribute("href"),
      );
      assert.equal(link.hostname, "calendar.google.com");
      assert.match(
        link.searchParams.get("dates"),
        /^\d{8}(T\d{6}Z)?\/\d{8}(T\d{6}Z)?$/,
      );
      assert.match(
        await panel.locator("a[download]").getAttribute("href"),
        /\.ics$/,
      );
      await p.keyboard.press("Escape");
      assert(!(await panel.isVisible()));
    }
    await p.click("#ft-campus");
    assert.equal(await p.locator(".campus:visible").count(), 3);
    await p.click("#ft-all");
    await p.click("#rt-today");
    await p.click("#rt-month");
    const date = p.locator("button.has").first();
    if (await date.count()) {
      await date.click();
      assert.equal(await p.locator("button.has[aria-pressed=true]").count(), 1);
      await p.click("#nextMonth");
      assert.equal(await p.locator("button.has[aria-pressed=true]").count(), 0);
    }
    assert.deepEqual(errors, []);
    console.log("journey OK");
  } finally {
    await browser.close();
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});

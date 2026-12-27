const mods =
    process.env.KKN_MODULES ||
    require("node:path").resolve("node_modules"),
  pw = require(mods + "/playwright"),
  assert = require("node:assert/strict"),
  baseURL = process.argv[2],
  errors = [];
const get = async (u) => {
  const r = await fetch(new URL(u, baseURL));
  assert.ok(r.ok, u + " " + r.status);
  return r.json();
};
(async () => {
  const [data, history] = await Promise.all([
    get("/data.json"),
    get("/history.json"),
  ]);
  const items = data.items,
    groups = items.length,
    posts = history.length;
  assert.equal(
    posts,
    items.reduce((n, i) => n + i.repeatCount, 0),
    "history vs repeatCount",
  );
  const regionCounts = (rows) => {
    const m = new Map();
    for (const i of rows) {
      const k = i.province || "Belum terpetakan";
      m.set(k, (m.get(k) || 0) + 1);
    }
    return [...m].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "id"));
  };
  const regions = regionCounts(items),
    top = regions.find(([n]) => n !== "Belum terpetakan");
  const zero = (() => {
    for (const p of [...new Set(items.map((i) => i.period).filter(Boolean))])
      for (const [n] of regions)
        if (
          !items.some(
            (i) => i.period === p && (i.province || "Belum terpetakan") === n,
          )
        )
          return [String(p), n];
  })();
  for (const width of [360, 1280]) {
    const browser = await pw.chromium.launch();
    try {
      const c = await browser.newContext({
          viewport: { width, height: 900 },
          baseURL,
        }),
        p = await c.newPage();
      p.setDefaultTimeout(9000);
      p.on("pageerror", (e) => errors.push(width + " " + e.message));
      p.on("console", (m) => {
        if (m.type() === "error")
          errors.push(width + " " + m.text().slice(0, 100));
      });
      const $ = (s) => p.locator(s).first();
      await p.goto("/statistik/");
      await $("#statuses [data-status]").first().waitFor();
      await p.evaluate(() => document.fonts.ready);
      assert.equal(
        await p.evaluate(
          () => document.documentElement.scrollWidth > innerWidth,
        ),
        false,
        "overflow " + width,
      );
      const metric = async (n) =>
        Number(await p.locator("#metrics strong").nth(n).textContent());
      assert.equal(await metric(0), groups);
      assert.equal(await metric(1), posts);
      assert.equal(
        await metric(2),
        new Set(items.map((i) => i.province).filter(Boolean)).size,
      );
      assert.equal(await metric(3), items.filter((i) => i.guideUrl).length);
      assert.equal(
        await metric(4),
        items.filter((i) => i.guideAnalyzed).length,
      );
      for (const k of ["open", "future", "unknown", "closed", "all"]) {
        const n =
          k === "all" ? groups : items.filter((i) => i.status === k).length;
        assert.equal(
          Number(
            await p
              .locator(`#statuses [data-status="${k}"] span`)
              .textContent(),
          ),
          n,
          "status " + k,
        );
      }
      assert.equal(await p.locator("#archive .record").count(), groups);
      assert.equal((await $("#found").textContent()).trim(), groups + " hasil");
      await $("#reposts").check();
      assert.equal(await p.locator("#archive .record").count(), posts);
      assert.equal((await $("#found").textContent()).trim(), posts + " hasil");
      await $("#reposts").uncheck();
      const rank = await p
        .locator("#ranking button")
        .evaluateAll((bs) =>
          bs.map((b) => [
            b.dataset.name,
            Number(b.querySelector("b").textContent),
          ]),
        );
      assert.deepEqual(new Map(rank), new Map(regions), "ranking counts");
      assert.ok(
        rank.every((r, i) => !i || rank[i - 1][1] >= r[1]),
        "ranking order",
      );
      const btn = p.locator(`#ranking button[data-name="${top[0]}"]`);
      await btn.click();
      assert.equal(await $("#province").inputValue(), top[0]);
      assert.equal(await metric(0), top[1]);
      assert.equal(await p.locator("#archive .record").count(), top[1]);
      assert.equal(await btn.getAttribute("aria-pressed"), "true");
      await $("#clearMap").click();
      assert.equal(await $("#province").inputValue(), "");
      assert.equal(await metric(0), groups);
      await $("#find").fill("XXNONE999");
      assert.equal(await p.locator("#archive .record").count(), 0);
      assert.match(await $("#archive").textContent(), /Tidak ada hasil/);
      await $("#find").fill("");
      if (zero) {
        await $("#period").selectOption(zero[0]);
        await $("#province").selectOption(zero[1]);
        assert.equal(await metric(0), 0);
        assert.equal(await p.locator("#archive .record").count(), 0);
        await $("#clearMap").click();
        await $("#period").selectOption("");
      }
      const expected = new Map();
      for (const i of items)
        if (i.region && i.clusters?.some(Boolean))
          expected.set(i.region, (expected.get(i.region) || 0) + 1);
      const actual = await p
        .locator("#breakdown table tbody tr")
        .evaluateAll((rows) =>
          rows.map((r) => [
            r.cells[0].textContent,
            Number(r.cells[r.cells.length - 1].textContent),
          ]),
        );
      assert.deepEqual(new Map(actual), expected, "regional counts");
      const off = p.locator("#official");
      assert.equal(await off.count(), 1, "official section");
      assert.ok(await off.isVisible(), "official visible");
      const ot = await off.innerText();
      for (const s of [
        "8.178",
        "32 provinsi",
        "298",
        "274",
        "132",
        "Periode II 2026",
      ])
        assert.ok(ot.includes(s), "official " + s);
      assert.ok(
        (await off.locator('a[href*="ugm.ac.id"]').count()) > 0,
        "official source",
      );
      console.log("atlas ok", width);
    } finally {
      await browser.close();
    }
  }
  assert.deepEqual(errors, []);
})().catch((e) => {
  console.error(e, errors.slice(0, 4));
  process.exit(1);
});

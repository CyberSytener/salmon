const assert = require("node:assert/strict");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { chromium } = require("../node_modules/playwright-core");

(async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const page = await browser.newPage({viewport: {width: 390, height: 844}});
    await page.goto(pathToFileURL(path.resolve("outputs/Redactor Windows/Pilot/Timer.html")).href);
    const expected = [
      ["Вручную", "A", "С поиском", "B"], ["С поиском", "A", "Вручную", "B"],
      ["Вручную", "B", "С поиском", "A"], ["С поиском", "B", "Вручную", "A"],
    ];
    for (const [index, [first, a, second, b]] of expected.entries()) {
      await page.locator("#scheme").selectOption(String(index + 1));
      const rows = page.locator("#tasks tr");
      assert.equal(await rows.count(), 6);
      assert.deepEqual(await rows.nth(0).locator("td").allTextContents().then((cells) => cells.slice(0, 2)),
        [first, "Cases/" + a + "/document.pdf"]);
      assert.deepEqual(await rows.nth(1).locator("td").allTextContents().then((cells) => cells.slice(0, 2)),
        [second, "Cases/" + b + "/document.pdf"]);
    }
    await page.getByLabel("Код участника").fill("CHECK-04");
    await page.locator("#compute").selectOption("cpu");
    await page.locator("#environment").selectOption("sandbox");
    const file = "Cases/B/document.pdf";
    await page.getByRole("button", { name: "Начать " + file, exact: true }).click();
    await page.reload();
    await page.getByRole("button", { name: "Завершить " + file, exact: true }).click();
    await page.getByLabel("Итог " + file, { exact: true }).selectOption("failed");
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.getByRole("button", { name: "Скачать журнал CSV" }).click(),
    ]);
    await download.saveAs(path.resolve("work/pilot-kit/controls/pilot-CHECK-04.csv"));
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    console.log("OK: all four schemes, timer reload, sandbox/CPU tagging and failed outcome.");
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

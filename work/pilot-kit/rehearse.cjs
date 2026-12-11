const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { pathToFileURL } = require("node:url");
const { chromium } = require("../node_modules/playwright-core");

const artifacts = path.resolve(process.env.REDACTOR_PILOT_BUNDLE || "outputs/Redactor Windows");
const pilot = path.join(artifacts, "Pilot");
const address = process.env.REDACTOR_PILOT_URL || "http://127.0.0.1:8770";
const work = path.resolve(process.env.REDACTOR_PILOT_FIXTURES || "work/pilot-kit");
const truth = JSON.parse(fs.readFileSync(path.join(work, "targets.json"), "utf8"));
const fileNames = { pdf: "document.pdf", photo: "photo.png", video: "video.mp4" };
const extension = { pdf: "pdf", photo: "png", video: "mp4" };

function covers(candidate, expected, minimum = 0.94) {
  if (!candidate) return false;
  const [x0, y0, x1, y1] = expected;
  const width = Math.max(0, Math.min(candidate[2], x1) - Math.max(candidate[0], x0));
  const height = Math.max(0, Math.min(candidate[3], y1) - Math.max(candidate[1], y0));
  return width * height >= (x1 - x0) * (y1 - y0) * minimum;
}

function temporalBox(item, time) {
  if (time < item.start || time > item.end) return null;
  const keys = item.keys;
  const upper = keys.findIndex(([stamp]) => stamp > time);
  if (upper < 0) return keys.at(-1)[1];
  if (!upper) return keys[0][1];
  const [a, box] = keys[upper - 1];
  const [b, right] = keys[upper];
  return box.map((v, index) => v + (right[index] - v) * (time - a) / (b - a));
}

function videoTargets(frames) {
  return ["face", "plate"].map((kind) => {
    const boxes = frames.map((frame) => frame.find((item) => item.kind === kind).box);
    return {
      page: 0,
      kind,
      box: [
        Math.min(...boxes.map((b) => b[0])), Math.min(...boxes.map((b) => b[1])),
        Math.max(...boxes.map((b) => b[2])), Math.max(...boxes.map((b) => b[3])),
      ],
      boxes,
    };
  });
}

async function ready(page, manual) {
  await page.goto(address + "/");
  await page.getByText("DeepSeek доступен", { exact: true }).waitFor();
  await page.getByRole("button", { name: "Профиль поиска" }).click();
  const dialog = page.getByRole("dialog", { name: "Передача подрядчику" });
  for (const input of await dialog.locator("input[type=checkbox]").all()) await input.setChecked(!manual);
  await dialog.getByRole("button", { name: "Применить" }).click();
}

async function draw(page, type, target) {
  if (type === "pdf") {
    while (await page.evaluate(() => state.page) < target.page) await page.locator("#next").click();
    while (await page.evaluate(() => state.page) > target.page) await page.locator("#previous").click();
  }
  if (await page.locator("#draw").getAttribute("aria-pressed") !== "true") await page.locator("#draw").click();
  if (type === "photo") await page.locator("#effect").selectOption(target.kind === "solid" ? "solid" : "blur");
  await page.waitForFunction((kind) => kind === "video"
    ? document.querySelector("#video").readyState >= 2
    : document.querySelector("#image").complete && document.querySelector("#image").naturalWidth > 0, type);
  const bounds = await page.locator("#page").boundingBox();
  const [x0, y0, x1, y1] = target.box;
  const pad = target.kind === "solid" ? 0.006 : 0.012;
  await page.mouse.move(bounds.x + (x0 - pad) * bounds.width, bounds.y + (y0 - pad) * bounds.height);
  await page.mouse.down();
  await page.mouse.move(bounds.x + (x1 + pad) * bounds.width, bounds.y + (y1 + pad) * bounds.height);
  await page.mouse.up();
}

async function review(page, type, variant) {
  const caseTargets = truth[variant][type];
  const targets = type === "video" ? videoTargets(caseTargets) : caseTargets;
  const candidates = await page.evaluate(() => state.findings.map(({page, kind, effect, box, keys, start, end}) =>
    ({page, kind, effect, box, keys, start, end})));
  const keep = new Set();
  let corrections = 0;
  for (const target of targets) {
    const match = candidates.findIndex((item) => {
      if (type === "video") {
        return item.kind === target.kind && target.boxes.every((box, i) => covers(temporalBox(item, i / 12), box));
      }
      if (type === "photo" && (target.kind === "solid" ? item.effect === "blur" : item.kind !== target.kind)) return false;
      return item.page === (target.page ?? 0) && covers(item.box, target.box, target.kind === "solid" ? 1 : 0.94);
    });
    if (match >= 0) keep.add(match);
    else {
      corrections++;
      await draw(page, type, target);
    }
  }
  for (let index = 0; index < candidates.length; index++) {
    if (!keep.has(index)) {
      corrections++;
      await page.locator("#results li").nth(index).getByRole("checkbox").uncheck();
    }
  }
  return corrections;
}

module.exports = { ready, review, fileNames, extension };

if (require.main === module) (async () => {
  const browser = await chromium.launch({ channel: "chrome", headless: true });
  try {
    const context = await browser.newContext({ viewport: { width: 1460, height: 1100 } });
    const errors = [];
    const timer = await context.newPage();
    const page = await context.newPage();
    for (const tab of [timer, page]) tab.on("pageerror", (error) => errors.push(error.message));
    await timer.goto(pathToFileURL(path.join(pilot, "Timer.html")).href);
    await timer.getByLabel("Код участника").fill("TECH01");
    for (const type of ["pdf", "photo", "video"]) {
      for (const [variant, mode] of [["A", "manual"], ["B", "assisted"]]) {
        await ready(page, mode === "manual");
        const name = fileNames[type];
        const file = "Cases/" + variant + "/" + name;
        await timer.getByRole("button", { name: "Начать " + file, exact: true }).click();
        await page.locator("#file").setInputFiles(path.join(pilot, "Cases", variant, name));
        await page.waitForFunction(() => !document.querySelector("#editor").hidden &&
          !document.querySelector("#download").disabled, null, { timeout: 180000 });
        const corrections = await review(page, type, variant);
        const download = page.waitForEvent("download", { timeout: 60000 });
        await page.locator("#download").click();
        if (await page.locator("#exportReview").isVisible()) await page.locator("#confirmExport").click();
        const output = path.join(work, variant + "-" + mode + "." + extension[type]);
        await (await download).saveAs(output);
        const verdict = JSON.parse(execFileSync(path.join(artifacts, "runtime/python/python.exe"),
          ["-B", path.join(work, "check.py"), variant, type, output], { encoding: "utf8" }));
        await timer.getByRole("button", { name: "Завершить " + file, exact: true }).click();
        await timer.getByLabel("Итог " + file, { exact: true }).selectOption(verdict.passed ? "passed" : "failed");
        const seconds = await timer.locator("#tasks tr").filter({ hasText: file }).locator(".seconds").innerText();
        console.log(JSON.stringify({ type, variant, mode, corrections, seconds, ...verdict }));
      }
    }
    const [log] = await Promise.all([
      timer.waitForEvent("download"),
      timer.getByRole("button", { name: "Скачать журнал CSV" }).click(),
    ]);
    await log.saveAs(path.join(work, "pilot-TECH01.csv"));
    await timer.screenshot({ path: path.join(work, "timer-proof.png") });
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

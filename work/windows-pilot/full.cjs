const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { chromium } = require("../node_modules/playwright-core");
const { ready, review, fileNames, extension } = require("./rehearse.cjs");

const bundle = process.env.REDACTOR_PILOT_BUNDLE;
const results = process.env.REDACTOR_PILOT_RESULTS;
const only = new Set(process.argv.slice(2));
const automatic = process.env.REDACTOR_PILOT_AUTOMATIC === "1";
const challenges = process.env.REDACTOR_PILOT_CHALLENGES === "1";
const variants = challenges ? Object.keys(require("./ocr-truth/cases.json")) : ["A", "B"];
const kinds = challenges ? ["pdf", "photo"] : ["pdf", "photo", "video"];

async function exportAndCheck(page, variant, kind, mode, details) {
  const download = page.waitForEvent("download", { timeout: 120000 });
  await page.locator("#download").click();
  if (await page.locator("#exportReview").isVisible()) await page.locator("#confirmExport").click();
  const output = path.join(results, `${variant}-${mode}.${extension[kind]}`);
  await (await download).saveAs(output);
  const checker = challenges ? "check-ocr-challenge.py" : "check.py";
  const verdict = JSON.parse(execFileSync(path.join(bundle, "runtime/python/python.exe"),
    ["-B", path.join(__dirname, checker), variant, kind, output], { encoding: "utf8" }));
  console.log(JSON.stringify({ variant, kind, mode, ...details, ...verdict }));
  if ((automatic || mode !== "auto") && !verdict.passed) process.exitCode = 1;
}

(async () => {
  const browser = await chromium.launch({ channel: "msedge", headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1460, height: 1100 } });
    page.on("pageerror", (error) => { console.log(`Browser error: ${error.message}`); process.exitCode = 1; });
    for (const kind of kinds) {
      for (const variant of variants) {
        if (only.size && !only.has(`${variant}-${kind}`)) continue;
        for (const manual of automatic ? [false] : [false, true]) {
          try {
            await ready(page, manual);
            const suite = challenges ? "Challenges" : "Cases";
            const name = challenges && kind === "photo" ? "photo.jpg" : fileNames[kind];
            const scans = [];
            const recordScan = (response) => {
              if (new URL(response.url()).pathname.startsWith("/api/scan/")) {
                scans.push(response.json().then(result => result.model).catch(() => "error"));
              }
            };
            page.on("response", recordScan);
            let modelStatuses;
            try {
              await page.locator("#file").setInputFiles(path.join(bundle, "Pilot", suite, variant, name));
              await page.waitForFunction(() => !document.querySelector("#editor").hidden &&
                !document.querySelector("#download").disabled, null, { timeout: 420000 });
              modelStatuses = await Promise.all(scans);
            } finally {
              page.off("response", recordScan);
            }
            const findings = await page.evaluate(() => state.findings.length);
            if (!manual) await exportAndCheck(page, variant, kind, "auto", { findings, modelStatuses });
            if (automatic) continue;
            const corrections = await review(page, kind, variant);
            await exportAndCheck(page, variant, kind, manual ? "manual" : "reviewed", { findings, corrections });
          } catch (error) {
            console.log(JSON.stringify({ variant, kind, manual, error: error.message }));
            process.exitCode = 1;
          }
        }
      }
    }
  } finally {
    await browser.close();
  }
})().catch((error) => { console.log(error.stack); process.exitCode = 1; });

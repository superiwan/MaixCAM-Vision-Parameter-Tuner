"use strict";

const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const { chromium } = require("playwright");
const tunerUrl = process.env.TUNER_URL || "http://127.0.0.1:51283";

(async () => {
  const projectRoot = path.resolve(__dirname, "..");
  const artifactDir = path.join(projectRoot, "artifacts");
  fs.mkdirSync(artifactDir, { recursive: true });

  const browser = await chromium.launch({
    headless: true,
    executablePath: "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
    proxy: { server: "http://127.0.0.1:7897", bypass: "127.0.0.1,localhost" },
  });
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1 });
  page.setDefaultTimeout(10000);
  const consoleErrors = [];
  page.on("console", (message) => {
    if (message.type() === "error") {
      const source = message.location().url || "unknown";
      consoleErrors.push(`${source}: ${message.text()}`);
      process.stderr.write(`console: ${source}: ${message.text()}\n`);
    }
  });
  page.on("requestfailed", (request) => process.stderr.write(`request failed: ${request.url()} ${request.failure()?.errorText}\n`));
  page.on("response", (response) => {
    if (response.url().includes("/api/") && !response.url().includes("/api/frame")) {
      process.stdout.write(`response: ${response.status()} ${response.url()}\n`);
    }
    if (response.status() >= 400) process.stderr.write(`bad response: ${response.status()} ${response.url()}\n`);
  });

  process.stdout.write("browser: navigate\n");
  // The app intentionally polls frames forever, so a network-idle state cannot occur.
  const navigation = await page.goto(tunerUrl, { waitUntil: "domcontentloaded" });
  process.stdout.write(`browser: root status ${navigation.status()}\n`);
  process.stdout.write("browser: wait for schema\n");
  await page.locator("#connection", { hasText: "ONLINE" }).waitFor();
  await page.locator(".parameter-control").first().waitFor();
  assert.ok(await page.locator(".parameter-control").count() >= 30);
  assert.equal(await page.locator(".control-description").count(), await page.locator(".parameter-control").count());
  assert.match(await page.locator("#processed-preview").getAttribute("src"), /^\/api\/frame/);
  assert.equal(await page.locator("#resolution").textContent(), "320×240");
  assert.equal(await page.locator("body").evaluate((element) => getComputedStyle(element).backgroundColor), "rgb(238, 243, 246)");

  const previewBox = await page.locator(".primary-preview").boundingBox();
  const diagnosticsBox = await page.locator(".diagnostics-panel").boundingBox();
  assert.ok(previewBox.x + previewBox.width <= diagnosticsBox.x, "performance metrics must stay outside the image");

  process.stdout.write("browser: freeze and resume\n");
  await page.locator("#freeze-button").click();
  await page.locator("#frozen-badge.visible").waitFor();
  assert.equal(await page.locator("#freeze-button").getAttribute("aria-pressed"), "true");
  assert.equal(await page.locator("#freeze-label").textContent(), "恢复实时");
  await page.locator("#freeze-button").click();
  await page.locator("#frozen-badge").waitFor({ state: "hidden" });

  process.stdout.write("browser: update gaussian\n");
  const gaussianToggle = page.locator('[data-key="gaussian.enabled"] input[type="checkbox"]');
  if (!(await gaussianToggle.isChecked())) {
    await page.locator('[data-key="gaussian.enabled"] .switch span').click();
    await page.waitForFunction(() => !document.querySelector('[data-key="gaussian.size"]').hidden);
  }
  const gaussianNumber = page.locator('[data-key="gaussian.size"] input[type="number"]');
  await gaussianNumber.fill("2");
  await gaussianNumber.dispatchEvent("change");
  await page.locator("#log-message", { hasText: "高斯核半径 → 2" }).waitFor();

  process.stdout.write("browser: enable binary\n");
  await page.locator('[data-key="binary.enabled"] .switch span').click();
  await page.waitForFunction(() => !document.querySelector('[data-key="binary.gray_range"]').hidden);

  process.stdout.write("browser: transport controls\n");
  await page.getByRole("button", { name: "暂停" }).click();
  await page.locator("#pause-button.active").waitFor();
  await page.getByRole("button", { name: "开始" }).click();
  await page.locator("#start-button.active").waitFor();

  process.stdout.write("browser: screenshot\n");
  await page.screenshot({ path: path.join(artifactDir, "vision-tuner-browser-smoke.png"), fullPage: true });
  assert.deepEqual(consoleErrors, []);
  await browser.close();
  process.stdout.write("BROWSER_SMOKE_OK\n");
})().catch((error) => {
  process.stderr.write(`${error.stack}\n`);
  process.exit(1);
});

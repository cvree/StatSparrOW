#!/usr/bin/env node
/* share-card.mjs: the picture Discord, Reddit, X and iMessage show
   under a link to the site (og:image), 1200 x 630.

       node tests/browser/share-card.mjs

   Needs Playwright (npm ci in tests/browser). It reads only the site's own fonts, mark and
   hero cutouts, and carries no numbers, so it does not go out of date. */
import { chromium } from "playwright";
import { pathToFileURL, fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { writeFileSync, rmSync } from "node:fs";

const ROOT = dirname(dirname(dirname(fileURLToPath(import.meta.url))));
const OUT = join(ROOT, "assets", "img", "brand", "share-card.jpg");

const html = `<!doctype html><meta charset="utf-8">
<link rel="stylesheet" href="assets/css/fonts.css">
<style>
  @font-face { font-family: Slant; src: url(assets/fonts/saira-condensed-700-slant8-latin.woff2); }
  * { margin: 0; box-sizing: border-box; }
  body { width: 1200px; height: 630px; overflow: hidden; position: relative;
         background: linear-gradient(180deg, #218FFE 0%, #1670dc 62%, #071A2D 130%); color: #F5F9FC; }
  .plate { position: absolute; left: -60px; top: 0; width: 690px; height: 630px;
           background: #071A2D; transform: skewX(-8deg); }
  .hero { position: absolute; }
  .h0 { left: 510px; height: 500px; bottom: 90px; }
  .h1 { left: 560px; height: 640px; bottom: -30px; }
  .foot { position: absolute; left: 0; right: 0; bottom: 0; height: 190px;
          background: linear-gradient(180deg, #071A2D00, #071A2D 88%); }
  .text { position: absolute; left: 60px; top: 62px; width: 560px; font-family: Slant; }
  .brand { display: flex; align-items: center; gap: 16px; font-size: 42px; letter-spacing: -.5px; }
  .brand img { width: 74px; }
  .brand span { opacity: .8; }
  h1 { font-size: 112px; line-height: .92; text-transform: uppercase; margin-top: 62px; }
  h1 b { color: #2EE8BD; font-weight: inherit; }
  p { font-size: 37px; line-height: 1.15; margin-top: 30px; }
</style>
<div class="plate"></div>
<img class="hero h0" src="assets/img/heroes/official/juno/cut.webp">
<img class="hero h1" src="assets/img/heroes/official/zarya/cut.webp">
<div class="foot"></div>
<div class="text">
  <div class="brand"><img src="assets/img/brand/statsparrow-on-dark.svg"><div><span>STAT</span>SPARROW</div></div>
  <h1>What <b>wins</b><br>in pro<br>Overwatch</h1>
  <p>OWCS hero picks, bans and comps</p>
</div>`;

const tmp = join(ROOT, ".share-card.tmp.html");
writeFileSync(tmp, html);
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1200, height: 630 } });
  await page.goto(pathToFileURL(tmp).href, { waitUntil: "load" });
  await page.evaluate(() => document.fonts.ready);
  await page.screenshot({ path: OUT, type: "jpeg", quality: 88 });
} finally {
  await browser.close();
  rmSync(tmp, { force: true });
}
console.log("wrote " + OUT);

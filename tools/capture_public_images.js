// Captures every public raster image and records where it came from.
//
//   node tools/capture_public_images.js && .venv/bin/python tools/public_provenance.py build
//
// Needs Playwright with Chromium. It serves site/ under the public base path, photographs the demo
// at 1440x900 CSS pixels with two device pixels each, renders the social card, and updates
// tools/public_image_sources.json. The digest an image replaces moves to its approved history.
const crypto = require("crypto");
const fs = require("fs");
const http = require("http");
const path = require("path");
const {chromium} = require("playwright");

const ROOT = path.resolve(__dirname, "..");
const IMAGES = path.join(ROOT, "site/assets/images");
const SOURCES = path.join(ROOT, "tools/public_image_sources.json");
const SOCIAL = "tools/public-assets/social-preview.html";
const VIEWS = ["entry", "report", "conversation", "timeline", "write", "workshop"];
const TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".json": "application/json", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".webp": "image/webp"};

const sha256 = (file) => crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");

function serve() {
  const server = http.createServer((request, response) => {
    let name = decodeURIComponent(new URL(request.url, "http://localhost").pathname);
    if (name.endsWith("/")) name += "index.html";
    const file = path.join(ROOT, path.normalize(name).replace(/^\/unflincher\//, "site/"));
    if (!file.startsWith(ROOT) || !fs.existsSync(file)) {
      response.writeHead(404).end();
      return;
    }
    response.writeHead(200, {"Content-Type": TYPES[path.extname(file)] || "application/octet-stream"});
    response.end(fs.readFileSync(file));
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

async function main() {
  const sources = JSON.parse(fs.readFileSync(SOURCES, "utf8"));
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}`;
  // The demo's light needs WebGL, which a machine without a GPU draws in software.
  const browser = await chromium.launch({args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"]});
  const runtime = `HeadlessChrome/${browser.version()}`;

  const encoder = await browser.newPage();

  async function toWebp(png) {
    const encoded = await encoder.evaluate(async (data) => {
      const bitmap = await createImageBitmap(await (await fetch(`data:image/png;base64,${data}`)).blob());
      const canvas = new OffscreenCanvas(bitmap.width, bitmap.height);
      canvas.getContext("2d").drawImage(bitmap, 0, 0);
      const blob = await canvas.convertToBlob({type: "image/webp", quality: 0.88});
      return Array.from(new Uint8Array(await blob.arrayBuffer()));
    }, png.toString("base64"));
    return Buffer.from(encoded);
  }

  async function capture(name, url, viewport, deviceScaleFactor, details) {
    const page = await browser.newPage({viewport, deviceScaleFactor, reducedMotion: "reduce"});
    await page.goto(base + url, {waitUntil: "networkidle"});
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(2500);
    const file = path.join(IMAGES, name);
    const previous = fs.existsSync(file) ? sha256(file) : null;
    const png = await page.screenshot();
    await page.close();
    // The pages use WebP, about a tenth of the size. Link previews still need PNG.
    fs.writeFileSync(file, name.endsWith(".webp") ? await toWebp(png) : png);
    const history = new Set(sources[name].approved_historical_sha256);
    if (previous) history.add(previous);
    history.delete(sha256(file));
    sources[name] = {
      ...sources[name],
      ...details,
      viewport: `${viewport.width}x${viewport.height}`,
      approved_historical_sha256: [...history].sort(),
      capture_command: "node tools/capture_public_images.js",
      runtime,
      source_ref: "",
      source_sha256: sha256(path.join(ROOT, details.source)),
    };
  }

  // The social card shows the entry view, so the demo comes first.
  for (const view of VIEWS) {
    const fixture = "site/data/sample-journal.json";
    await capture(`demo-${view}.webp`, `/unflincher/demo/?view=${view}&capture=1`, {width: 1440, height: 900}, 2, {
      source: "site/assets/js/demo.js", fixture, fixture_sha256: sha256(path.join(ROOT, fixture)),
    });
  }
  await capture("social-preview.png", `/${SOCIAL}`, {width: 1280, height: 640}, 1, {source: SOCIAL});

  await browser.close();
  server.close();
  fs.writeFileSync(SOURCES, `${JSON.stringify(sources, null, 2)}\n`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});

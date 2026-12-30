// Rebuild the favicons from icon.svg, or replace the homepage social images.
//
//   node scripts/optimize-icons.mjs                        favicon.ico and apple-touch-icon.png
//   node scripts/optimize-icons.mjs wide.png [square.png]  assets/og.png (1200x630), assets/og-square.png (1200x1200)
//
// Needs sharp (npm i --no-save sharp). Social images are told apart by their size.
import { readFile, writeFile } from "node:fs/promises";
import sharp from "sharp";

const ROOT = new URL("../", import.meta.url);
const SOCIAL = { "1200x630": "assets/og.png", "1200x1200": "assets/og-square.png" };

function fail(message) {
  console.error(`Nothing was changed. ${message}`);
  process.exit(1);
}

// A palette makes a smaller PNG; use one only if it loses nothing.
async function losslessPng(image) {
  const { data, info } = await image.toColourspace("srgb").removeAlpha().raw().toBuffer({ resolveWithObject: true });
  const png = (options) => sharp(data, { raw: info }).png({ compressionLevel: 9, ...options }).toBuffer();
  const palette = await png({ palette: true, dither: 0, effort: 10 });
  const same = data.equals(await sharp(palette).toColourspace("srgb").removeAlpha().raw().toBuffer());
  return same ? palette : png({ palette: false });
}

// An .ico holding one PNG.
function ico(png, size) {
  const header = Buffer.alloc(22);
  header.writeUInt16LE(1, 2); // type: icon
  header.writeUInt16LE(1, 4); // number of images
  header.writeUInt8(size, 6);
  header.writeUInt8(size, 7);
  header.writeUInt16LE(1, 10); // colour planes
  header.writeUInt16LE(32, 12); // bits per pixel
  header.writeUInt32LE(png.length, 14);
  header.writeUInt32LE(header.length, 18); // where the PNG starts
  return Buffer.concat([header, png]);
}

async function icons() {
  const svg = await readFile(new URL("icon.svg", ROOT), "utf8");
  const favicon = await losslessPng(sharp(Buffer.from(svg)));
  // iOS rounds the corners, so the letters are larger and centred: 4x on a 180px square, not 3.75x.
  const touch = svg.replace('width="48" height="48" viewBox="0 0 48 48"', 'width="180" height="180" viewBox="1.5 2 45 45"');
  if (touch === svg) fail("icon.svg no longer starts with a 48x48 size and viewBox: update the crop in this script.");
  return { "favicon.ico": ico(favicon, 48), "apple-touch-icon.png": await losslessPng(sharp(Buffer.from(touch))) };
}

async function socialImages(paths) {
  const files = {};
  for (const path of paths) {
    const image = sharp(path);
    const { width, height } = await image.metadata().catch((error) => fail(`${path}: ${error.message}`));
    const target = SOCIAL[`${width}x${height}`];
    if (!target) fail(`${path} is ${width}x${height}. Export it at exactly 1200x630 or 1200x1200.`);
    if (files[target]) fail(`${path}: two images are ${width}x${height}.`);
    if (!(await image.stats()).isOpaque) fail(`${path} has transparent areas. Export it on a solid background.`);
    files[target] = await losslessPng(image);
  }
  return files;
}

const paths = process.argv.slice(2);
// Work everything out before writing anything, so a failure leaves the site as it was.
const files = paths.length ? await socialImages(paths) : await icons();
for (const [path, content] of Object.entries(files)) {
  await writeFile(new URL(path, ROOT), content);
  console.log(`${path} (${(content.length / 1024).toFixed(1)} KB)`);
}

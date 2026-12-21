// Pixel work for the cleanup view (ADR 0010 #2, #7). A picture is { source, width, height, url }:
// `source` is what canvas can draw (full resolution), `url` is what the page shows.

export const MAX_EDGE = 1600;
const JPEG_QUALITY = 0.92;

export const isSvg = (file) => file.type === "image/svg+xml" || /\.svg$/i.test(file.name);

// The browser applies the photo's EXIF rotation here, so what is cropped is what is seen.
export async function openPicture(blob) {
  const url = URL.createObjectURL(blob);
  const source = new Image();
  source.src = url;
  try { await source.decode(); } catch (e) { URL.revokeObjectURL(url); throw e; }
  return { source, width: source.naturalWidth, height: source.naturalHeight, url };
}

function draw(source, x, y, w, h, width = w, height = h) {
  const canvas = document.createElement("canvas");
  canvas.width = width; canvas.height = height;
  const ctx = canvas.getContext("2d");
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(source, x, y, w, h, 0, 0, width, height);
  return canvas;
}

const toBlob = (canvas, type) => new Promise((ok, fail) => canvas.toBlob((b) => (b ? ok(b) : fail(new Error("The image could not be saved."))), type, JPEG_QUALITY));

function reduced(pic, edge) {
  const k = Math.min(1, edge / Math.max(pic.width, pic.height));
  return draw(pic.source, 0, 0, pic.width, pic.height, Math.max(1, Math.round(pic.width * k)), Math.max(1, Math.round(pic.height * k)));
}

function isTransparent(canvas) {
  const { data } = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height);
  for (let i = 3; i < data.length; i += 4) if (data[i] < 255) return true;
  return false;
}

// PNG when there is transparency, JPEG when not; the long edge at most 1600 px and never over maxBytes.
export async function encode(pic, maxBytes = Infinity) {
  for (let edge = Math.min(MAX_EDGE, Math.max(pic.width, pic.height)); ; edge = Math.floor(edge * 0.85)) {
    const canvas = reduced(pic, edge);
    const blob = await toBlob(canvas, isTransparent(canvas) ? "image/png" : "image/jpeg");
    if (blob.size <= maxBytes || edge < 64) return blob;
  }
}

// `box` is in fractions of the picture; the cut is made at full resolution.
export async function cropPicture(pic, box) {
  const x = Math.round(box.x * pic.width), y = Math.round(box.y * pic.height);
  const w = Math.min(pic.width - x, Math.round(box.width * pic.width)), h = Math.min(pic.height - y, Math.round(box.height * pic.height));
  const source = draw(pic.source, x, y, w, h);
  const cut = { source, width: w, height: h };
  return { ...cut, url: URL.createObjectURL(await toBlob(reduced(cut, MAX_EDGE), "image/png")) };
}

export const cleanedFile = (blob, name) =>
  new File([blob], `${name.replace(/\.[^.]+$/, "")}${blob.type === "image/png" ? ".png" : ".jpg"}`, { type: blob.type });

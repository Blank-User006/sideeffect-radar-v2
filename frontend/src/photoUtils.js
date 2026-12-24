// Prepares a photo in the browser before upload: fixes rotation, shrinks it, and
// re-encodes it as a new JPEG. Re-encoding drops EXIF data such as GPS location.
// The server cleans every photo again, so this is a first layer, not the only one.

export const MAX_PHOTOS = 2;
const MAX_SIDE = 1600;
const MAX_FILE_BYTES = 15 * 1024 * 1024;

export async function preparePhoto(file) {
  if (!file.type.startsWith("image/")) {
    throw new Error("Please choose a photo (JPG or PNG).");
  }
  if (file.size > MAX_FILE_BYTES) {
    throw new Error("That photo is too large. Please choose one under 15 MB.");
  }
  let bitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    throw new Error("That photo could not be opened. Please choose a JPG or PNG photo.");
  }
  const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
  const w = Math.max(1, Math.round(bitmap.width * scale));
  const h = Math.max(1, Math.round(bitmap.height * scale));
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, w, h);
  ctx.drawImage(bitmap, 0, 0, w, h);
  if (bitmap.close) bitmap.close();
  const dataUrl = canvas.toDataURL("image/jpeg", 0.85);
  return { dataUrl, base64: dataUrl.split(",")[1] };
}

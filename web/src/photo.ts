export class PhotoTooLarge extends Error {}
export type HeifReply = ImageData | "tooLarge" | null;

async function decodeHeif(file: File, signal: AbortSignal) {
  // Bound the compressed input too, before copying it into Wasm memory.
  if (file.size > 64 * 1024 * 1024) throw new PhotoTooLarge();
  // One worker per import so the Wasm heap and all image handles are
  // released before we start rendering or decoding another photo.
  const worker = new Worker(new URL("./heif-worker.js", import.meta.url));
  try {
    return await new Promise<ImageData>((resolve, reject) => {
      signal.addEventListener("abort", () => reject(signal.reason), {once: true});
      worker.onerror = event => {
        event.preventDefault();
        reject(Error(event.message));
      };
      worker.onmessageerror = reject;
      worker.onmessage = ({data}: MessageEvent<HeifReply>) => {
        if (data === "tooLarge") reject(new PhotoTooLarge());
        else if (data) resolve(data);
        else reject(Error("Cannot decode HEIF"));
      };
      worker.postMessage(file);
    });
  } finally {
    worker.terminate();
  }
}

export async function decode(blob: Blob, signal: AbortSignal) {
  try {
    return await createImageBitmap(blob, {imageOrientation: "from-image"});
  } catch (error) {
    // Camera pickers can omit the MIME type or change the filename. Check
    // the file type box for HEVC stills or a generic HEIF container.
    if (!(blob instanceof File)) throw error;
    const brand = await blob.slice(4, 12).text();
    if (!/^ftyp(hei[cxms]|hev[cxms]|mif1|msf1)$/.test(brand)) throw error;
    signal.throwIfAborted();
    return decodeHeif(blob, signal);
  }
}

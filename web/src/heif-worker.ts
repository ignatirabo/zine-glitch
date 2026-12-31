// Classic worker for libheif-js's separate JS and Wasm files. Its generated
// C bindings omit the high-level HeifDecoder interface.
declare function importScripts(url: string): void;
interface HeifImage {
  is_primary(): boolean;
  get_width(): number;
  get_height(): number;
  display(target: ImageData, done: (pixels: ImageData | null) => void): void;
}
declare function libheif(options: {wasmBinary: ArrayBuffer}): {
  HeifDecoder: new () => {decode(bytes: Uint8Array): HeifImage[]};
};

function finish(reply: import("./photo.js").HeifReply) {
  self.postMessage(reply, {transfer: reply instanceof ImageData ? [reply.data.buffer] : []});
}

// display() decodes in an async callback outside the try block below.
self.onunhandledrejection = () => finish(null);
self.onmessage = async ({data: file}: MessageEvent<File>) => {
  try {
    importScripts("./libheif.js");
    const wasm = await fetch("./libheif.wasm");
    if (!wasm.ok) throw Error("Cannot load HEIF decoder");
    const {HeifDecoder} = libheif({wasmBinary: await wasm.arrayBuffer()});
    const images = new HeifDecoder().decode(new Uint8Array(await file.arrayBuffer()));
    const primary = images.find(image => image.is_primary());
    if (!primary) throw Error("Missing primary image");
    const width = primary.get_width(), height = primary.get_height();
    // Allow 24 MP camera photos. At 25 MP the RGBA buffer alone is 100 MB,
    // in addition to the decoder heap and the previous edit.
    if (width * height > 25_000_000) {
      finish("tooLarge");
      return;
    }
    primary.display(new ImageData(width, height), finish);
  } catch {
    finish(null);
  }
};

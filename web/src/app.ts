import type { Settings } from "./effect.js";
import type { Job, PresetId, RenderId, Reply } from "./worker.js";
import { text, type Message } from "./language.js";
import { decode, PhotoTooLarge } from "./photo.js";

const get = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;
const input = (id: string) => get<HTMLInputElement>(id);
const workerURL = new URL("./worker.js", import.meta.url);
const worker = new Worker(workerURL, {type: "module"});
const samples = new Worker(workerURL, {type: "module"});
let original = get<HTMLCanvasElement>("original");
let result = get<HTMLCanvasElement>("result");
const download = get<HTMLButtonElement>("download");
const sliders = ["period", "pixel", "phase", "color"].map(input);
const status = get("status"), seed = input("seed");
const presets = document.querySelectorAll<HTMLButtonElement>("[data-period]");
let image: ImageData | null = null;
let filename = "", active = false, revision = 0, photo = 0;
let request = new AbortController(), readyRevision = -1;
let opening = false, workerFailed = false;
let message: Message | null = null;
const bloom = { name: "Bloom", path: "./bloom-source.png", divider: "28" };
const landscape = { name: "landscape.jpg", path: "./landscape.jpg", divider: "39" };
type Source = File | typeof bloom;
type PendingPhoto = {id: number; file: Source; pixels: ImageData; canvas?: HTMLCanvasElement};
let pending: PendingPhoto | null = null, nextId = 0;
let nextSample = landscape;
const defaults = settings();
const root = document.documentElement;

function report(key: Message | null) {
  message = key;
  status.textContent = key ? text(key) : "";
}

function label(id: string, title: string) {
  get(id).setAttribute("aria-label", title);
  get(id).title = title;
}

function appearance(lang: string, dark: boolean) {
  root.lang = lang;
  root.dataset.theme = dark ? "dark" : "light";
  get("en").setAttribute("aria-pressed", String(lang === "en"));
  get("es").setAttribute("aria-pressed", String(lang === "es-AR"));
  for (const element of document.querySelectorAll<HTMLElement>("[data-text]")) {
    element.textContent = text(element.dataset.text as Message);
  }
  for (const id of ["compare", "plus", "minus", "menu", "close", "shuffle"] as const) {
    label(id, text(id));
  }
  label("theme", text(dark ? "light" : "dark"));
  label("expand", text(get("proof").classList.contains("expanded") ? "collapse" : "expand"));
  get<HTMLAnchorElement>("python").href = "https://github.com/ignatirabo/zine-glitch" +
    (lang === "en" ? "#quick-start" : "/blob/main/README.es.md#primeros-pasos");
  label("sample", text("sample") + " " + nextSample.name);
  document.querySelector(".masthead p")!.textContent = text(nextSample === landscape ? "intro" : "photoIntro");
  report(message);
  showValues();
}

get("en").onclick = () => appearance("en", root.dataset.theme === "dark");
get("es").onclick = () => appearance("es-AR", root.dataset.theme === "dark");
get("theme").onclick = () => appearance(root.lang, root.dataset.theme !== "dark");

const menu = get("menu");
const help = document.querySelector("dialog")!;
menu.onclick = () => menu.setAttribute("aria-expanded", String(menu.getAttribute("aria-expanded") !== "true"));
document.addEventListener("click", event => {
  if (!menu.contains(event.target as Node)) menu.setAttribute("aria-expanded", "false");
});
get("help").onclick = () => help.showModal();
get("close").onclick = () => help.close();

// Only run the three preset examples on a new photo. Bound the cost
// independently of the original resolution and the user's dot size.
function thumbnails() {
  const preview = document.createElement("canvas");
  const scale = Math.min(1, 480 / Math.max(original.width, original.height));
  const width = preview.width = Math.max(1, Math.round(original.width * scale));
  const height = preview.height = Math.max(1, Math.round(original.height * scale));
  const ctx = preview.getContext("2d")!;
  ctx.drawImage(original, 0, 0, width, height);
  const rgba = ctx.getImageData(0, 0, width, height).data.buffer;
  presets.forEach((button, index) => {
    const canvas = button.querySelector("canvas")!;
    canvas.getContext("2d")!.clearRect(0, 0, canvas.width, canvas.height);
    const settings = {...defaults, period: Number(button.dataset.period)};
    samples.postMessage({id: {photo, index}, width, height, settings, rgba} satisfies Job<PresetId>);
  });
}

samples.onmessage = ({data}: MessageEvent<Reply<PresetId>>) => {
  if (data.id.photo !== photo || "error" in data) return;
  const target = presets[data.id.index].querySelector("canvas")!;
  const source = document.createElement("canvas");
  source.width = data.width;
  source.height = data.height;
  source.getContext("2d")!.putImageData(new ImageData(new Uint8ClampedArray(data.rgba), data.width), 0, 0);
  target.getContext("2d")!.drawImage(source, 0, 0, target.width, target.height);
};

function settings(): Settings {
  return {period: input("period").valueAsNumber, seed: seed.valueAsNumber,
    phase: input("phase").valueAsNumber, pixel: input("pixel").valueAsNumber || null,
    color: input("color").valueAsNumber};
}

function render() {
  const source = pending?.pixels ?? image;
  if (!source || (opening && !pending) || active || !seed.validity.valid || workerFailed) return;
  try {
    const rgba = source.data.slice().buffer;
    const id = {photo: pending?.id ?? photo, revision};
    worker.postMessage({id, width: source.width, height: source.height,
      settings: settings(), rgba} satisfies Job<RenderId>, [rgba]);
    active = true;
  } catch {
    if (pending) failedImport("renderError");
    else report("renderError");
  }
}

function showValues() {
  for (const slider of sliders) {
    const percent = (slider.valueAsNumber - Number(slider.min)) / (Number(slider.max) - Number(slider.min));
    slider.style.setProperty("--fill", percent * 100 + "%");
    const out = slider.parentElement!.querySelector("output")!;
    out.value = slider.value || "0";
    if (slider.id === "pixel" && slider.value === "0") out.value = "Auto";
    if (slider.id === "phase") out.value = slider.valueAsNumber.toFixed(2);
    if (slider.id === "color") out.value = slider.valueAsNumber.toFixed(1);
    if (root.lang === "es-AR") out.value = out.value.replace(".", ",");
    slider.setAttribute("aria-valuetext", out.value);
  }
  presets.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.period === input("period").value)));
}

function change() {
  showValues();
  ++revision;
  download.disabled = true;
  if (!pending && (!image || opening)) return;
  report(workerFailed ? "workerError" : seed.validity.valid ? "processing" : "invalid");
  render();
}

// While dragging, keep one in-flight job and render the newest settings
// next. Never enable a download of a stale preview.
worker.onmessage = ({data}: MessageEvent<Reply<RenderId>>) => {
  active = false;
  if (pending && data.id.photo === pending.id) {
    if (data.id.revision !== revision) return render();
    if ("error" in data) return failedImport("renderError");
    try {
      showPhoto(pending, new ImageData(new Uint8ClampedArray(data.rgba), data.width));
    } catch {
      failedImport("renderError");
    }
    return;
  }
  const failed = "error" in data;
  if (data.id.photo === photo && !failed) {
    const pixels = new Uint8ClampedArray(data.rgba);
    result.getContext("2d")!.putImageData(new ImageData(pixels, data.width, data.height), 0, 0);
  }
  if (pending || data.id.revision !== revision || data.id.photo !== photo) {
    render();
    return;
  }
  if (!failed) readyRevision = revision;
  if (message === "processing") report(failed ? "renderError" : null);
  download.disabled = opening || failed;
};
worker.onerror = () => {
  workerFailed = true;
  if (pending) return failedImport("workerError");
  report("workerError");
  download.disabled = true;
};

function failedImport(reason: Message) {
  pending = null;
  opening = false;
  report(reason);
  download.disabled = readyRevision !== revision;
  if (download.disabled) render();
}

function stage(target: HTMLCanvasElement, source: ImageBitmap | ImageData) {
  const canvas = target.cloneNode() as HTMLCanvasElement;
  canvas.width = source.width;
  canvas.height = source.height;
  const ctx = canvas.getContext("2d", {willReadFrequently: target === original})!;
  if (source instanceof ImageData) ctx.putImageData(source, 0, 0);
  else ctx.drawImage(source, 0, 0);
  if (ctx.isContextLost()) throw Error("Canvas unavailable");
  return canvas;
}

// Keep both previous canvases and the export until the new photo's first
// full-size render succeeds, including allocation of its output canvas.
function showPhoto({id, file, pixels, canvas}: PendingPhoto, output: ImageData) {
  const before = canvas ?? stage(original, pixels);
  const after = stage(result, output);
  original.replaceWith(before);
  result.replaceWith(after);
  original = before;
  result = after;
  photo = id;
  image = pixels;
  pending = null;
  opening = false;
  readyRevision = ++revision;
  const {width, height} = pixels;
  get("stage").style.setProperty("--ratio", String(width / height));
  filename = file.name.replace(/\.[^.]+$/, "") + "_glitched.png";
  get("name").textContent = file.name;
  get("size").textContent = width + " × " + height + " px";
  nextSample = file === bloom ? landscape : bloom;
  setZoom(1);
  input("compare").value = file instanceof File ? bloom.divider : file.divider;
  compare();
  report(null);
  appearance(root.lang, root.dataset.theme === "dark");
  download.disabled = false;
  thumbnails();
}

async function load(file: Source) {
  request.abort();
  pending = null;
  request = new AbortController();
  const {signal} = request;
  opening = true;
  download.disabled = true;
  report("opening");
  try {
    const blob = file instanceof File ? file : await (await fetch(file.path, {signal})).blob();
    const source = await decode(blob, signal);
    try {
      if (signal.aborted) return;
      const id = ++nextId;
      if (source instanceof ImageData) {
        pending = {id, file, pixels: source};
      } else {
        const canvas = stage(original, source);
        const pixels = canvas.getContext("2d")!.getImageData(0, 0, source.width, source.height);
        pending = {id, file, pixels, canvas};
      }
    } finally {
      if (source instanceof ImageBitmap) source.close();
    }
    if (workerFailed) return failedImport("workerError");
    report(seed.validity.valid ? "processing" : "invalid");
    render();
  } catch (error) {
    if (signal.aborted) return;
    failedImport(error instanceof PhotoTooLarge ? "tooLarge" : "readError");
  }
}

get("open").onclick = () => input("file").click();
get("sample").onclick = () => void load(nextSample);
input("file").onchange = () => {
  const file = input("file").files?.[0];
  if (file) void load(file);
  input("file").value = "";
};
function compare() {
  const percent = input("compare").valueAsNumber;
  get("stage").style.setProperty("--cut", percent + "%");
  document.querySelector<HTMLElement>(".before")!.hidden = percent < 22;
  document.querySelector<HTMLElement>(".after")!.hidden = percent > 78;
}
input("compare").oninput = compare;

let zoom = 1;
function setZoom(value: number) {
  zoom = value;
  get("image").style.setProperty("--zoom", String(zoom));
  get<HTMLButtonElement>("plus").disabled = zoom >= 4;
  get<HTMLButtonElement>("minus").disabled = zoom <= .5;
}
get("plus").onclick = () => setZoom(zoom * 2);
get("minus").onclick = () => setZoom(zoom / 2);
get("fit").onclick = () => setZoom(1);

function expand() {
  const expanded = get("proof").classList.toggle("expanded");
  for (const other of document.querySelectorAll<HTMLElement>("header, .masthead, aside, footer"))
    other.inert = expanded;
  label("expand", text(expanded ? "collapse" : "expand"));
  get("expand").querySelector("use")!.setAttribute("href", expanded ? "icons.svg#close" : "icons.svg#expand");
}
get("expand").onclick = expand;
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && get("proof").classList.contains("expanded")) expand();
  if (event.key === "Escape") menu.setAttribute("aria-expanded", "false");
});
for (const field of [...sliders, seed]) field.oninput = change;
presets.forEach(b => b.onclick = () => {
  input("period").value = b.dataset.period!;
  change();
});
get("reset").onclick = () => {
  for (const field of [...sliders, seed]) field.value = field.defaultValue;
  change();
};
get("shuffle").onclick = () => {
  const previous = seed.value;
  do {
    seed.value = String(Math.floor(Math.random() * 1_000_000));
  } while (seed.value === previous);
  change();
};
download.onclick = () => {
  const name = filename;
  const current = revision;
  report("exporting");
  download.disabled = true;
  result.toBlob(blob => {
    if (current === revision && !opening) {
      download.disabled = false;
      report(blob ? null : "exportError");
    }
    if (!blob) return;
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
  }, "image/png");
};
appearance(navigator.language.startsWith("es") ? "es-AR" : "en", matchMedia("(prefers-color-scheme: dark)").matches);
void load(bloom);

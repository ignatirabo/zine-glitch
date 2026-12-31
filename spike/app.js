const get = id => document.getElementById(id);
const canvas = document.querySelector("canvas"), ctx = canvas.getContext("2d");
const form = document.querySelector("form");
const worker = new Worker("./worker.js", {type:"module"});
const status = text => { get("status").textContent = text; };
let source, result, timer, active = false, waiting = false, original = false;
let revision = 0, loadId = 0;

function refresh() {
  if (source && (original || result)) ctx.putImageData(original ? source : result, 0, 0);
  get("compare").textContent = original ? "Show effect" : "Show original";
}
function render() {
  if (!source || active || !waiting) return;
  active = true;
  waiting = false;
  const {width,height,data} = source;
  const rgba = data.slice().buffer;
  const settings = Object.fromEntries([...form.querySelectorAll("input")].map(i => [i.id,i.valueAsNumber]));
  settings.pixel ||= null;
  worker.postMessage({id:revision, width,height,rgba,settings}, [rgba]);
}
function schedule() {
  revision++;
  clearTimeout(timer);
  waiting = false;
  for (const output of form.querySelectorAll("output")) {
    const input = get(output.htmlFor[0]);
    output.value = input.id === "pixel" && input.value === "0" ? "Auto" : input.value;
  }
  get("save").disabled = true;
  get("compare").disabled = true;
  if (!form.checkValidity()) return status("Use a non-negative integer seed.");
  if (!source) return;
  status("Printing…");
  timer = setTimeout(() => { waiting = true; render(); }, 70);
}
worker.onmessage = ({data}) => {
  active = false;
  if (data.id === revision) {
    if (data.error) return status(data.error);
    result = new ImageData(new Uint8ClampedArray(data.rgba),data.width,data.height);
    original = false;
    refresh();
    status("Chroma " + data.timings.chroma_ms.toFixed(1) + " ms");
    get("save").disabled = get("compare").disabled = false;
  }
  render();
};
worker.onerror = () => status("Worker failed. Serve this folder over HTTP.");

async function load(file) {
  const current = ++loadId;
  revision++;
  source = result = null;
  get("save").disabled = get("compare").disabled = true;
  status("Opening…");
  try {
    const bitmap = await createImageBitmap(file ?? await (await fetch("./bloom.png")).blob(),
                                           {imageOrientation:"from-image"});
    try {
      if (current !== loadId) return;
      const {width,height} = bitmap;
      if (width*height > 32000000 || Math.max(width,height) > 65535)
        throw Error("Choose a smaller image (up to 32 MP).");
      canvas.width = width;
      canvas.height = height;
      ctx.drawImage(bitmap,0,0);
      source = ctx.getImageData(0,0,width,height);
      get("name").textContent = file?.name ?? "Bloom";
      get("dimensions").textContent = width + " × " + height;
      original = false;
      schedule();
    } finally { bitmap.close(); }
  } catch (err) {
    if (current === loadId) status(err.message || "Unable to open image.");
  }
}

form.oninput = schedule;
form.onreset = () => queueMicrotask(schedule);
form.onsubmit = e => e.preventDefault();
get("compare").onclick = () => { original = !original; refresh(); };
get("open").onclick = () => get("file").click();
get("file").onchange = e => {
  if (e.target.files[0]) load(e.target.files[0]);
  e.target.value = "";
};
document.ondragover = e => e.preventDefault();
document.ondrop = e => {
  e.preventDefault();
  if (e.dataTransfer.files[0]) load(e.dataTransfer.files[0]);
};
get("save").onclick = () => {
  const output = document.createElement("canvas");
  output.width = result.width;
  output.height = result.height;
  output.getContext("2d").putImageData(result,0,0);
  const name = get("name").textContent.replace(/\.[^.]*$/, "") + "_glitched.png";
  output.toBlob(blob => {
    if (!blob) return status("PNG export failed.");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
  }, "image/png");
};
load();

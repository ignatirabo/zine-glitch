const get = (id) => document.getElementById(id);
const input = (id) => get(id);
const worker = new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
const original = get("original"), result = get("result");
const download = get("download");
const sliders = ["period", "pixel", "phase", "color"].map(input);
const status = get("status"), seed = input("seed");
const presets = document.querySelectorAll("[data-period]");
let image = null;
let filename = "", active = false, revision = 0, photo = 0, started = 0;
function settings() {
    return { period: input("period").valueAsNumber, seed: seed.valueAsNumber,
        phase: input("phase").valueAsNumber, pixel: input("pixel").valueAsNumber || null,
        color: input("color").valueAsNumber };
}
function render() {
    if (!image || active || !seed.validity.valid)
        return;
    active = true;
    started = performance.now();
    const rgba = image.data.slice().buffer;
    worker.postMessage({ id: [photo, revision], width: image.width, height: image.height,
        settings: settings(), rgba }, [rgba]);
}
function change() {
    for (const slider of sliders) {
        const out = slider.parentElement.querySelector("output");
        out.value = slider.value || "0";
        if (slider.id === "pixel" && slider.value === "0")
            out.value = "Auto";
        if (slider.id === "phase")
            out.value = slider.valueAsNumber.toFixed(2);
        if (slider.id === "color")
            out.value = slider.valueAsNumber.toFixed(1);
    }
    presets.forEach(b => b.setAttribute("aria-pressed", String(b.dataset.period === input("period").value)));
    ++revision;
    download.disabled = true;
    status.textContent = seed.validity.valid ? "Processing…" : "Enter a non-negative integer seed.";
    render();
}
// While dragging, keep one in-flight job and render the newest settings
// next. Never enable a download of a stale preview.
worker.onmessage = ({ data }) => {
    active = false;
    if (data.id[0] === photo && !data.error) {
        const pixels = new Uint8ClampedArray(data.rgba);
        result.getContext("2d").putImageData(new ImageData(pixels, data.width, data.height), 0, 0);
    }
    if (data.id[1] !== revision || data.id[0] !== photo) {
        render();
        return;
    }
    status.textContent = data.error || Math.round(performance.now() - started) + " ms";
    download.disabled = !!data.error;
};
worker.onerror = () => {
    status.textContent = "Worker unavailable. Serve the page over HTTP.";
    download.disabled = true;
};
async function load(blob, name) {
    const token = ++photo;
    image = null;
    download.disabled = true;
    status.textContent = "Opening…";
    try {
        const source = await createImageBitmap(blob, { imageOrientation: "from-image" });
        try {
            if (token !== photo)
                return;
            const { width, height } = source;
            for (const canvas of [original, result]) {
                canvas.width = width;
                canvas.height = height;
            }
            const ctx = original.getContext("2d", { willReadFrequently: true });
            ctx.drawImage(source, 0, 0);
            image = ctx.getImageData(0, 0, width, height);
            filename = name.replace(/\.[^.]+$/, "") + "_glitched.png";
            get("name").textContent = name;
            get("size").textContent = width + " × " + height + " px";
            change();
        }
        finally {
            source.close();
        }
    }
    catch {
        if (token === photo)
            status.textContent = "Cannot read this image. Try a smaller PNG or JPEG.";
    }
}
get("open").onclick = () => input("file").click();
input("file").onchange = () => {
    const file = input("file").files?.[0];
    if (file)
        void load(file, file.name);
    input("file").value = "";
};
input("compare").oninput = () => {
    const style = get("stage").style;
    style.setProperty("--cut", input("compare").value + "%");
    style.setProperty("--visible-left", input("compare").value + "cqw");
};
for (const field of [...sliders, seed])
    field.oninput = change;
presets.forEach(b => b.onclick = () => {
    input("period").value = b.dataset.period;
    change();
});
get("reset").onclick = () => {
    for (const field of [...sliders, seed])
        field.value = field.defaultValue;
    change();
};
download.onclick = () => {
    const name = filename;
    result.toBlob(blob => {
        if (!blob) {
            status.textContent = "PNG export failed.";
            return;
        }
        const link = document.createElement("a");
        link.href = URL.createObjectURL(blob);
        link.download = name;
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 60_000);
    }, "image/png");
};
change();
fetch("./bloom.png").then(r => r.blob()).then(blob => {
    if (!photo)
        void load(blob, "Bloom");
}).catch(() => { if (!photo)
    status.textContent = "Open a local image to begin."; });
export {};

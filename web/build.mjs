import { copyFileSync, cpSync, readFileSync, writeFileSync } from "node:fs";

const output = "dist/zine-glitch";
cpSync("public", output, { recursive: true });
for (const name of ["bloom-source", "bloom-5", "signal"]) {
  copyFileSync(`../design-previews/patterns/${name}.png`, `${output}/${name}.png`);
}

let notices = readFileSync("NOTICES.txt", "utf8");
const decoder = "node_modules/libheif-js/libheif-wasm";
for (const asset of ["libheif.js", "libheif.wasm"]) {
  copyFileSync(`${decoder}/${asset}`, `${output}/${asset}`);
}
notices += `\n\n${readFileSync(`${decoder}/LICENSE`, "utf8")}`;
for (const [pkg, font] of [
  ["@fontsource/anton", "anton-latin-400-normal"],
  ["@fontsource/ibm-plex-mono", "ibm-plex-mono-latin-600-normal"],
  ["@fontsource-variable/geist", "geist-latin-wght-normal"],
]) {
  const path = `node_modules/${pkg}`;
  copyFileSync(`${path}/files/${font}.woff2`, `${output}/${font}.woff2`);
  notices += `\n\n${pkg}\n${readFileSync(`${path}/LICENSE`, "utf8")}`;
}
writeFileSync(`${output}/NOTICES.txt`, notices);

// Build the Authoring Studio's code editor from the versions in package-lock.json.
//
// Usage:
//   node tools/build_studio_editor.mjs          write the files below
//   node tools/build_studio_editor.mjs --check  rebuild in memory; exit 1 if they differ
//
// Writes studio/vendor/codemirror.js, a minified bundle of CodeMirror 6 and its
// Lezer parsers exposed as window.AgrarianEditor, and
// studio/vendor/codemirror-licences.txt, the licence of every bundled package.
// The output is deterministic, so the check proves the committed bundle was made
// from the locked versions and nothing else.

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const vendor = path.join(root, "studio", "vendor");
const bundlePath = path.join(vendor, "codemirror.js");
const licencePath = path.join(vendor, "codemirror-licences.txt");

const ENTRY = `
import { basicSetup } from "codemirror";
import { EditorView, Decoration } from "@codemirror/view";
import { EditorState, StateField, StateEffect } from "@codemirror/state";
import { markdown } from "@codemirror/lang-markdown";
window.AgrarianEditor = { basicSetup, EditorView, Decoration, EditorState, StateField, StateEffect, markdown };
`;

const result = await build({
  stdin: { contents: ENTRY, resolveDir: root, sourcefile: "studio-editor-entry.js", loader: "js" },
  absWorkingDir: root,
  bundle: true,
  minify: true,
  format: "iife",
  legalComments: "none",
  metafile: true,
  write: false,
  logLevel: "error",
  banner: {
    js: "// CodeMirror 6 and Lezer, bundled for the Authoring Studio by tools/build_studio_editor.mjs.\n"
      + "// MIT licences: see codemirror-licences.txt next to this file.",
  },
});

const packages = new Set();
for (const input of Object.keys(result.metafile.inputs)) {
  const match = input.match(/node_modules\/((?:@[^/]+\/)?[^/]+)\//);
  if (match) packages.add(match[1]);
}

const licenceFile = (dir) => ["LICENSE", "LICENSE.md", "LICENSE.txt", "license"]
  .map((name) => path.join(dir, name))
  .find((candidate) => fs.existsSync(candidate));

const sections = [...packages].sort().map((name) => {
  const dir = path.join(root, "node_modules", name);
  const manifest = JSON.parse(fs.readFileSync(path.join(dir, "package.json"), "utf8"));
  const file = licenceFile(dir);
  if (!file) throw new Error(`${name}: no licence file found`);
  const text = fs.readFileSync(file, "utf8").trim();
  return `${name} ${manifest.version} (${manifest.license})\n\n${text}\n`;
});
const licences = "Packages bundled in codemirror.js, with their licences.\n\n"
  + sections.join("\n" + "-".repeat(72) + "\n\n");
const bundle = result.outputFiles[0].text;

if (process.argv.includes("--check")) {
  const stale = [[bundlePath, bundle], [licencePath, licences]]
    .filter(([file, text]) => !fs.existsSync(file) || fs.readFileSync(file, "utf8") !== text)
    .map(([file]) => path.relative(root, file));
  if (stale.length) {
    console.error(`Out of date: ${stale.join(", ")}. Run npm run build:studio-editor.`);
    process.exit(1);
  }
  console.log(`Studio editor up to date: ${packages.size} packages`);
} else {
  fs.mkdirSync(vendor, { recursive: true });
  fs.writeFileSync(bundlePath, bundle);
  fs.writeFileSync(licencePath, licences);
  console.log(`Wrote ${path.relative(root, bundlePath)} (${bundle.length} bytes, ${packages.size} packages)`);
}
